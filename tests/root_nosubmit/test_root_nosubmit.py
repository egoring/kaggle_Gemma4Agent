"""analysis/root_nosubmit.py 단위 시험 (kanban t_23e70f26). 실행: python3 tests/root_nosubmit/test_root_nosubmit.py (pytest 가 있으면 pytest 도 된다).
재구성 함수(diff 적용·write_file 교체·시점 자르기·새 파일 제외)와 끝난 방식 분류, v29 시간 추정 산식을 가짜 입력으로 검사한다."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "analysis"))
import root_nosubmit as N  # noqa: E402
import reviewtool_summary as R  # noqa: E402

ORIG = "\n".join(f"line{i}" for i in range(1, 201)) + "\n"


def edit(ord_, path, diff, status="ok", **a):
    return {"ord": ord_, "name": "edit_file", "args": {"filepath": path, **a}, "obs": {"status": status, "filepath": path, "diff": diff}, "counted": True}


def write(ord_, path, content):
    return {"ord": ord_, "name": "write_file", "args": {"filepath": path, "content": content}, "obs": {"status": "ok", "filepath": path}, "counted": True}


D1 = "--- a/m.py\n+++ b/m.py\n@@ -10,3 +10,4 @@\n line10\n+inserted\n line11\n line12\n"
# D1 로 1줄 늘어난 뒤 원본 100번째 줄(현재 101번째) 근처 수정
D2 = "--- a/m.py\n+++ b/m.py\n@@ -101,3 +101,3 @@\n line99\n-line100\n+CHANGED\n line101\n"


class TestReconstruct(unittest.TestCase):
    def test_apply_diff_inserts_and_shifts(self):
        # 앞선 편집으로 줄 번호가 밀려도 맥락 일치 위치를 찾아 적용한다
        patch, rp = N.reconstruct({"m.py": ORIG}, [edit(1, "m.py", D1), edit(2, "m.py", D2)])
        self.assertEqual(rp.failed, [])
        hs = N.S.hunks(patch)
        self.assertEqual(len(hs), 2)
        self.assertEqual(hs[0][0], "m.py")
        self.assertEqual((hs[0][1], hs[0][2]), (8, 13))      # 원본 줄 범위: 삽입 위치 10 뒤, 앞뒤 맥락 3줄
        self.assertEqual((hs[1][1], hs[1][2]), (97, 103))    # 원본 100번째 줄 (D1 의 이동 보정 후)

    def test_cutoff_applies_only_calls_up_to_k(self):
        calls = [edit(1, "m.py", D1), edit(2, "m.py", D2)]
        p0, _ = N.reconstruct({"m.py": ORIG}, calls, upto_ord=0)
        p1, _ = N.reconstruct({"m.py": ORIG}, calls, upto_ord=1)
        p2, _ = N.reconstruct({"m.py": ORIG}, calls, upto_ord=2)
        self.assertEqual(p0, "")
        self.assertEqual(len(N.S.hunks(p1)), 1)
        self.assertEqual(len(N.S.hunks(p2)), 2)

    def test_write_file_replaces_existing_and_new_file_excluded(self):
        new_body = ORIG.replace("line50\n", "line50\nextra\n")
        calls = [write(1, "m.py", new_body), write(2, "repro.py", "print(1)\n")]
        patch, rp = N.reconstruct({"m.py": ORIG, "repro.py": None}, calls)
        self.assertIn("m.py", patch)
        self.assertNotIn("repro.py", patch)    # 저장소에 없던 파일은 패치에서 뺀다
        self.assertEqual(len(N.S.hunks(patch)), 1)

    def test_failed_edit_status_and_unmatched_diff_are_not_applied(self):
        bad = edit(1, "m.py", "@@ -5,1 +5,1 @@\n-nomatch\n+x\n")
        err = edit(2, "m.py", D1, status="error")
        patch, rp = N.reconstruct({"m.py": ORIG}, [bad, err])
        self.assertEqual(patch, "")
        self.assertEqual(len(rp.failed), 1)    # 맥락 불일치 diff 만 실패로 기록, status=error 호출은 무시

    def test_coverage_of_reconstructed_patch_uses_reviewtool_definition(self):
        gold = "diff --git a/m.py b/m.py\n--- a/m.py\n+++ b/m.py\n@@ -12,1 +12,1 @@\n-x\n+y\n@@ -150,1 +150,1 @@\n-x\n+y\n"
        patch, _ = N.reconstruct({"m.py": ORIG}, [edit(1, "m.py", D1)])
        self.assertEqual(R.coverage_all(gold, patch), (1, 2))    # 첫 hunk 만 +-60행 안, 분모는 정답 hunk 전부


class TestPointCoverageRules(unittest.TestCase):
    GOLD = "diff --git a/m.py b/m.py\n--- a/m.py\n+++ b/m.py\n@@ -12,1 +12,1 @@\n-x\n+y\n"

    @staticmethod
    def sh(ord_, cmd):
        return {"ord": ord_, "name": "run_command", "args": {"command": cmd}, "obs": {}, "counted": True}

    @staticmethod
    def exists(p):
        return p in ("m.py", "pkg/mod.py")

    def test_shell_write_targets_detection(self):
        T = N.shell_write_targets
        self.assertEqual(T("sed -i 's/a/b/g' rich/panel.py"), ["rich/panel.py"])
        self.assertEqual(T("echo x >> docs/a.md"), ["docs/a.md"])
        self.assertEqual(T("cat <<EOF > m.py\nx\nEOF"), ["m.py"])
        self.assertEqual(T("python3 -c \"open('m.py','w').write('x')\""), ["m.py"])
        self.assertIn("?", T("git checkout -- m.py"))
        # 읽기 전용·stderr 리다이렉트는 쓰기가 아니다
        self.assertEqual(T("sed -n '1,5p' m.py"), [])
        self.assertEqual(T("python3 t.py 2>&1 | tail -5"), [])
        self.assertEqual(T("grep -n x m.py > /dev/null"), [])

    def test_shell_edit_of_existing_file_before_point_is_unreconstructable(self):
        calls = [self.sh(1, "sed -i 's/a/b/' m.py"), edit(2, "m.py", D1), self.sh(3, "pytest")]
        # 시점 K=2 뒤에 편집이 있다(ord 3 은 읽기만이지만 아래에서 ord 4 편집 추가)
        calls.append(edit(4, "m.py", D2))
        r = N.point_coverage(calls, 3, {"m.py": ORIG}, self.GOLD, (1, 1), self.exists)
        self.assertEqual(r["basis"], "재구성 불가")
        self.assertIsNone(r["cov"])
        self.assertIn("run_command", r["reason"])

    def test_new_repro_file_shell_write_does_not_block_reconstruction(self):
        calls = [self.sh(1, "echo 'print(1)' > repro.py"), edit(2, "m.py", D1), edit(3, "m.py", D2)]
        r = N.point_coverage(calls, 2, {"m.py": ORIG}, self.GOLD, (1, 1), self.exists)
        self.assertEqual(r["basis"], "재구성")
        self.assertEqual(r["cov"], [1, 1])

    def test_no_edit_after_point_uses_final_value_exactly(self):
        # 셸 편집과 적용 실패가 시점 앞에 있어도, 시점 뒤 편집이 없으면 최종 값을 그대로 쓴다(정확)
        bad = edit(2, "m.py", "@@ -5,1 +5,1 @@\n-nomatch\n+x\n")
        calls = [self.sh(1, "sed -i 's/a/b/' m.py"), bad, {"ord": 3, "name": "submit_patch", "args": {}, "obs": {}, "counted": True}]
        r = N.point_coverage(calls, 2, {"m.py": ORIG}, self.GOLD, (2, 4), self.exists)
        self.assertEqual((r["basis"], r["cov"]), ("정확", [2, 4]))

    def test_failed_edit_before_point_is_unreconstructable_when_edits_follow(self):
        bad = edit(1, "m.py", "@@ -5,1 +5,1 @@\n-nomatch\n+x\n")
        calls = [bad, edit(2, "m.py", D1), edit(3, "m.py", D2)]
        r = N.point_coverage(calls, 2, {"m.py": ORIG}, self.GOLD, (1, 1), self.exists)
        self.assertEqual(r["basis"], "재구성 불가")
        self.assertIn("적용 실패", r["reason"])

    def test_reviewer_edit_disables_exact(self):
        calls = [edit(1, "m.py", D1)]
        r = N.point_coverage(calls, 1, {"m.py": ORIG}, self.GOLD, (1, 1), self.exists, final_is_root_final=False)
        self.assertEqual(r["basis"], "재구성")


class TestMisc(unittest.TestCase):
    def test_end_mode_priority(self):
        self.assertEqual(N.end_mode(False, True, False, "tool"), "reviewer")
        self.assertEqual(N.end_mode(True, False, True, "time"), "submit")
        self.assertEqual(N.end_mode(False, False, True, "time"), "time_cap")
        self.assertEqual(N.end_mode(False, False, False, "tool"), "budget")
        self.assertEqual(N.end_mode(False, False, False, "none"), "other_no_submit")

    def test_estimate_v29_formula_and_cap(self):
        rows = [{"time_cap": False, "root_only_s": 100.0}, {"time_cap": True, "root_only_s": 200.0}]
        m, per = N.estimate_v29(rows, 10.0, 3, True)
        self.assertEqual(per, [130.0, 480.0])
        self.assertEqual(m, 305.0)
        m2, per2 = N.estimate_v29(rows, 10.0, 3, False)
        self.assertEqual(per2, [130.0, 230.0])

    def test_parse_diff_hunks_counts(self):
        hs = N.parse_diff_hunks(D1)
        self.assertEqual(len(hs), 1)
        self.assertEqual(hs[0]["old"], ["line10", "line11", "line12"])
        self.assertEqual(hs[0]["new"], ["line10", "inserted", "line11", "line12"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
