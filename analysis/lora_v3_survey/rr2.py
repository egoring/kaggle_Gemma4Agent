#!/usr/bin/env python3
"""Strict HTTP-Range parquet column reader (reviewer-bot conditions, task t_ebaa65b0).

- Only `requests` Range calls. No HfFileSystem / fsspec / pyarrow remote file objects.
- Plan: tail (suffix range, default 64 KiB, enlarged if footer is bigger) -> footer metadata ->
  column-chunk byte ranges of the wanted columns -> fetch only those ranges.
- Planned bytes are computed BEFORE fetching the chunks. > PER_FILE_CAP -> not fetched, marked unconfirmed.
- Cumulative actual bytes > CARD_CAP -> abort card.
- Non-206 response -> abort immediately, file marked unconfirmed.
- Every request's actual body length is appended to results/external_survey/range_bytes.jsonl.
pyarrow is used only locally to decode bytes already in memory (sparse in-memory file; reading an
un-fetched byte range raises, so nothing can be read implicitly).
"""
import io, json, os, re, time
import requests
import pyarrow.parquet as pq

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
OUT = os.path.join(ROOT, 'results', 'external_survey')
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'range_bytes_v3.jsonl')
PER_FILE_CAP = 50 * 1000 * 1000      # 50 MB (decimal, conservative)
CARD_CAP = 500 * 1000 * 1000         # 500 MB per card
TAIL = 65536
HDRS = {'Accept-Encoding': 'identity'}


class Abort(Exception):
    pass


class SparseFile(io.RawIOBase):
    """Virtual file of `size` bytes; only registered ranges are readable."""
    def __init__(self, size):
        self.size = size; self.pos = 0; self.parts = []   # (start, bytes)
    def add(self, start, data):
        self.parts.append((start, data))
    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos
    def read(self, n=-1):
        if n < 0: n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0: return b''
        s, e = self.pos, self.pos + n
        for st, d in self.parts:
            if st <= s and e <= st + len(d):
                self.pos = e
                return d[s - st:e - st]
        raise Abort(f'read of un-fetched range {s}-{e}')
    def readinto(self, b):
        d = self.read(len(b)); b[:len(d)] = d; return len(d)


class Budget:
    def __init__(self, card):
        self.card = card; self.total = 0

    def get(self, url, file_label, kind, rng):
        r = requests.get(url, headers={**HDRS, 'Range': rng}, timeout=120, allow_redirects=True)
        n = len(r.content)
        self.total += n
        with open(LOG, 'a') as f:
            f.write(json.dumps({'card': self.card, 'file': file_label, 'kind': kind, 'range': rng, 'status': r.status_code,
                                'body_bytes': n, 'content_range': r.headers.get('Content-Range'), 't': int(time.time())}) + '\n')
        if r.status_code != 206:
            raise Abort(f'status {r.status_code} (not 206) for {file_label} {rng}')
        if self.total > CARD_CAP:
            raise Abort(f'card cap exceeded: {self.total}')
        return r


def plan_file(url, label, cols, budget):
    """Returns (pyarrow table dict or None, info). info has planned/actual bytes and status."""
    info = {'file': label, 'columns': cols, 'status': None}
    start_total = budget.total
    r = budget.get(url, label, 'tail', f'bytes=-{TAIL}')
    m = re.match(r'bytes (\d+)-(\d+)/(\d+)', r.headers.get('Content-Range', ''))
    size = int(m.group(3)); tail = r.content
    flen = int.from_bytes(tail[-8:-4], 'little')
    assert tail[-4:] == b'PAR1', 'bad magic'
    tail_start = size - len(tail)
    if flen + 8 > len(tail):
        # fetch only the missing prefix of the footer (not the part already in the tail)
        need_start = size - flen - 8
        r2 = budget.get(url, label, 'footer_prefix', f'bytes={need_start}-{tail_start - 1}')
        tail = r2.content + tail; tail_start = need_start
    sf = SparseFile(size); sf.add(tail_start, tail)
    pf = pq.ParquetFile(sf)   # local decode of footer only
    md = pf.metadata
    names = [md.schema.column(i).path.split('.')[0] for i in range(md.num_columns)]   # top-level names (nested list columns have several leaves)
    use = [c for c in cols if c in names]
    info['missing_columns'] = [c for c in cols if c not in names]
    ranges = []
    for rg in range(md.num_row_groups):
        for c in use:
          for li in [k for k, nm in enumerate(names) if nm == c]:
            cc = md.row_group(rg).column(li)
            st = cc.dictionary_page_offset if cc.has_dictionary_page and cc.dictionary_page_offset else cc.data_page_offset
            ranges.append((st, cc.total_compressed_size))
    planned = sum(l for _, l in ranges)
    info.update(file_size=size, num_rows=md.num_rows, row_groups=md.num_row_groups, n_ranges=len(ranges),
                planned_chunk_bytes=planned, bytes_before_chunks=budget.total - start_total)
    if budget.total - start_total + planned > PER_FILE_CAP:
        info['status'] = f'unconfirmed (chunk {planned/1e6:.1f} MB > per-file cap 50 MB)'
        info['actual_bytes'] = budget.total - start_total
        return None, info
    # merge adjacent ranges to cut request count
    ranges.sort(); merged = []
    for st, l in ranges:
        if merged and st <= merged[-1][0] + merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][0] + merged[-1][1], st + l) - merged[-1][0])
        else:
            merged.append((st, l))
    for st, l in merged:
        rr = budget.get(url, label, 'chunk', f'bytes={st}-{st + l - 1}')
        if len(rr.content) != l:
            raise Abort(f'chunk length mismatch {len(rr.content)} != {l}')
        sf.add(st, rr.content)
    t = pq.ParquetFile(sf).read(columns=use).to_pydict()
    info['status'] = 'ok'; info['actual_bytes'] = budget.total - start_total
    info['planned_total_bytes'] = info['bytes_before_chunks'] + planned   # tail + footer prefix + chunks
    return t, info


def hf_url(ds, path):
    return f'https://huggingface.co/datasets/{ds}/resolve/main/{path}'
