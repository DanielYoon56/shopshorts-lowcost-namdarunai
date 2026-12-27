import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / ".agents"
        / "skills"
        / "remotion-render"
        / "scripts"
    ),
)

import render as remotion_render  # noqa: E402


class RemotionRenderTests(unittest.TestCase):
    def test_missing_public_cut_image_stops_before_render(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "outputs" / "project"
            assets_dir = project_dir / "assets"
            assets_dir.mkdir(parents=True)
            (assets_dir / "01_Cut1_Hook.jpg").write_bytes(b"image")
            (project_dir / "scene_data.json").write_text(
                json.dumps([{"scene_id": 1, "start": 0, "end": 1, "text_blocks": []}]),
                encoding="utf-8",
            )
            remotion_dir = root / "my-video"
            (remotion_dir / "src").mkdir(parents=True)
            (remotion_dir / "public" / "outputs").mkdir(parents=True)

            with (
                patch.object(remotion_render, "OUTPUTS_DIR", str(root / "outputs")),
                patch.object(remotion_render, "REMOTION_DIR", str(remotion_dir)),
                patch.object(sys, "argv", ["render.py", str(project_dir)]),
                patch.object(remotion_render.shutil, "copy2"),
                patch.object(remotion_render.subprocess, "Popen") as popen,
            ):
                self.assertEqual(remotion_render.main(), 1)

            popen.assert_not_called()
            self.assertFalse((project_dir / "temp_props.json").exists())

    def test_remotion_process_failure_returns_nonzero(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "outputs" / "project"
            project_dir.mkdir(parents=True)
            assets_dir = project_dir / "assets"
            assets_dir.mkdir()
            (assets_dir / "01_Cut1_Hook.jpg").write_bytes(b"image")
            (project_dir / "scene_data.json").write_text(
                json.dumps([{"scene_id": 1, "start": 0, "end": 1, "text_blocks": []}]),
                encoding="utf-8",
            )
            remotion_dir = root / "my-video"
            (remotion_dir / "src").mkdir(parents=True)
            (remotion_dir / "public" / "outputs").mkdir(parents=True)

            process = Mock()
            process.stdout = io.StringIO("💡 Remotion failed\n")
            process.wait.return_value = 1

            with (
                patch.object(remotion_render, "OUTPUTS_DIR", str(root / "outputs")),
                patch.object(remotion_render, "REMOTION_DIR", str(remotion_dir)),
                patch.object(sys, "argv", ["render.py", str(project_dir)]),
                patch.object(remotion_render.subprocess, "Popen", return_value=process),
            ):
                self.assertEqual(remotion_render.main(), 1)

            public_image = remotion_dir / "public" / "outputs" / "project" / "assets" / "01_Cut1_Hook.jpg"
            self.assertEqual(public_image.read_bytes(), b"image")
            self.assertFalse((project_dir / "temp_props.json").exists())

    def test_valid_output_after_complete_encoding_survives_process_shutdown_crash(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project_dir = root / "outputs" / "project"
            project_dir.mkdir(parents=True)
            assets_dir = project_dir / "assets"
            assets_dir.mkdir()
            (assets_dir / "01_Cut1_Hook.jpg").write_bytes(b"image")
            (project_dir / "scene_data.json").write_text(
                json.dumps([{"scene_id": 1, "start": 0, "end": 1, "text_blocks": []}]),
                encoding="utf-8",
            )
            (project_dir / "output.mp4").write_bytes(b"validated video")
            remotion_dir = root / "my-video"
            (remotion_dir / "src").mkdir(parents=True)
            (remotion_dir / "public" / "outputs").mkdir(parents=True)

            process = Mock()
            process.stdout = io.StringIO("Encoded 10/10\n")
            process.wait.return_value = 3221226505

            with (
                patch.object(remotion_render, "OUTPUTS_DIR", str(root / "outputs")),
                patch.object(remotion_render, "REMOTION_DIR", str(remotion_dir)),
                patch.object(sys, "argv", ["render.py", str(project_dir)]),
                patch.object(
                    remotion_render,
                    "validate_render_output",
                    return_value=(True, ""),
                ),
                patch.object(remotion_render.subprocess, "Popen", return_value=process),
            ):
                self.assertEqual(remotion_render.main(), 0)

            self.assertFalse((project_dir / "temp_props.json").exists())


if __name__ == "__main__":
    unittest.main()
