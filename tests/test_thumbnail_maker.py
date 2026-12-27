import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from thumbnail_maker import _fit_thumbnail_text, generate_shorts_thumbnail


class ThumbnailTextLayoutTests(unittest.TestCase):
    def test_long_copy_wraps_and_fits_with_large_text(self):
        copy_text = "겨울철에도 따뜻하고 전기요금 부담까지 줄여주는 난방기\n작은 공간도 빠르게 훈훈하게"
        canvas = Image.new("RGB", (1080, 1920))
        font, layout, _ = _fit_thumbnail_text(copy_text, ImageDraw.Draw(canvas))

        self.assertGreater(font.size, 58)
        self.assertGreater(len(layout), 2)
        for _, _, bbox in layout:
            self.assertLessEqual(bbox[2] - bbox[0], 1000)

        text_height = sum(bbox[3] - bbox[1] for _, _, bbox in layout) + (len(layout) - 1) * 18
        self.assertLessEqual(text_height, 600)

    def test_thumbnail_regeneration_keeps_9_by_16_canvas(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project = Path(temp_dir)
            assets = project / "assets"
            assets.mkdir()
            background = assets / "01_Cut1_Hook.jpg"
            Image.new("RGB", (1080, 1920), color=(30, 40, 50)).save(background)

            output = generate_shorts_thumbnail(
                str(project),
                copy_text="겨울철에도 따뜻하고 전기요금 부담까지 줄여주는 난방기\n작은 공간도 빠르게 훈훈하게",
                bg_image_path=str(background),
            )

            with Image.open(output) as thumbnail:
                self.assertEqual(thumbnail.size, (1080, 1920))


if __name__ == "__main__":
    unittest.main()
