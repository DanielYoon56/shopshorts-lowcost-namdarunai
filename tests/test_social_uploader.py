import unittest
from unittest.mock import patch

from social_uploader import COUPANG_PARTNERS_DISCLOSURE, build_youtube_description
from ai_researcher import convert_coupang_affiliate_url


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

    @patch("ai_researcher.coupang_crawler.partners_deeplink")
    def test_converts_coupang_url_to_partner_link(self, partners_deeplink):
        partners_deeplink.return_value = {
            "links": [{"short_url": "https://link.coupang.com/a/example"}]
        }

        result = convert_coupang_affiliate_url(
            "https://www.coupang.com/vp/products/12345"
        )

        self.assertEqual(result, "https://link.coupang.com/a/example")

    def test_preserves_existing_partner_link(self):
        result = convert_coupang_affiliate_url(
            "https://link.coupang.com/a/example"
        )

        self.assertEqual(result, "https://link.coupang.com/a/example")
