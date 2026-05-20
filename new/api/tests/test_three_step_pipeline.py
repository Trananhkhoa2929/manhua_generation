import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from api.schemas import PipelineCreateRequest, StepName, StepStatus
from api.services.session_store import create_session
from api.settings import Settings


class ThreeStepPipelineTests(unittest.TestCase):
    def test_step_names_only_include_three_step_flow(self):
        self.assertEqual(
            [step.value for step in StepName],
            ["enhance", "generate", "refine"],
        )

    def test_create_session_marks_generate_as_first_enabled_step(self):
        session = create_session(
            PipelineCreateRequest(
                prompt="portrait of a woman in golden hour",
                enable_enhance=False,
                enable_generate=True,
                enable_refine=True,
            )
        )

        self.assertEqual(session.current_step, StepName.GENERATE)
        self.assertEqual(session.steps["enhance"].status, StepStatus.SKIPPED)
        self.assertEqual(session.steps["generate"].status, StepStatus.PENDING)
        self.assertEqual(session.steps["refine"].status, StepStatus.PENDING)

    def test_settings_resolve_separate_zimage_turbo_and_zimage_endpoints(self):
        settings = Settings(
            RUNPOD_ENDPOINT_ID="default-endpoint",
            ZIMAGE_TURBO_ENDPOINT_ID="turbo-endpoint",
            ZIMAGE_ENDPOINT_ID="base-endpoint",
            QWEN_ENDPOINT_ID="qwen-endpoint",
        )

        self.assertEqual(settings.get_endpoint_id("zimage-turbo"), "turbo-endpoint")
        self.assertEqual(settings.get_endpoint_id("zimage"), "base-endpoint")
        self.assertEqual(settings.get_endpoint_id("refine"), "base-endpoint")
        self.assertEqual(settings.get_endpoint_id("qwen"), "qwen-endpoint")


if __name__ == "__main__":
    unittest.main()
