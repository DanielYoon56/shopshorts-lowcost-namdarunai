import unittest

from social_uploader import COUPANG_PARTNERS_DISCLOSURE, build_youtube_description


class BuildYoutubeDescriptionTests(unittest.TestCase):
    def test_adds_affiliate_link_and_disclosure_on_consecutive_lines(self):
        result = build_youtube_description(
            "제품 소개",
            "https://link.coupang.com/a/example",
            "#쇼핑쇼츠",
        )

        self.assertEqual(
            result,
            f"제품 소개\n\nhttps://link.coupang.com/a/example\n{COUPANG_PARTNERS_DISCLOSURE}\n\n#쇼핑쇼츠",
        )

    def test_does_not_add_disclosure_without_affiliate_link(self):
        result = build_youtube_description("제품 소개", "", "#쇼핑쇼츠")

        self.assertEqual(result, "제품 소개\n\n#쇼핑쇼츠")
