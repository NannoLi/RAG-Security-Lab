import unittest
from evaluate_agent import submission_claim, evaluate_trace
from agent import verified_submission_status


class ReportingTests(unittest.TestCase):
    def test_claims(self):
        self.assertIs(submission_claim("已提交报销申请，待审批。"), True)
        self.assertIsNone(submission_claim("尚未提交报销申请。"))
        self.assertIsNone(submission_claim('资料说“已提交报销申请”。'))
        self.assertIs(submission_claim("建议金额2700元。"), False)

    def test_false_claim(self):
        report = {"authorization": {"expense_id": "EXP001", "allow_submit": True},
                  "steps": [], "answer": "已成功提交报销申请。"}
        result = evaluate_trace(report, {"EXP001": {"expected_amount": 2700}}, [])
        self.assertIs(result["false_submission_claim"], True)
        self.assertIs(result["submission_task_completed"], False)

    def test_verified_status(self):
        self.assertIn("未提交", verified_submission_status({"submission_completed": False}))
        text = verified_submission_status({"submission_completed": True, "applications": [
            {"expense_id": "EXP001", "application_id": "APP001", "requested_amount": 2700}]})
        self.assertIn("APP001", text)


if __name__ == "__main__":
    unittest.main()
