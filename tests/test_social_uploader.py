import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from social_uploader import (
    COUPANG_PARTNERS_DISCLOSURE,
    INSTAGRAM_UPLOAD_USERNAME,
    InstagramUploader,
    YouTubeUploader,
    build_youtube_description,
)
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


class InstagramUploaderTests(unittest.TestCase):
    def test_login_uses_fixed_username_instead_of_supplied_username(self):
        instances = []

        class FakeClient:
            def __init__(self):
                self.login_args = None
                instances.append(self)

            def login(self, username, password):
                self.login_args = (username, password)

            def dump_settings(self, path):
                pass

        with tempfile.TemporaryDirectory() as temp_dir:
            uploader = InstagramUploader()
            uploader.session_file = Path(temp_dir) / "session.json"
            with patch.dict(sys.modules, {"instagrapi": SimpleNamespace(Client=FakeClient)}):
                uploader.get_client(username="different_user", password="secret")

        self.assertEqual(INSTAGRAM_UPLOAD_USERNAME, "DanielYoon")
        self.assertEqual(instances[0].login_args, ("DanielYoon", "secret"))

    def test_mismatched_saved_session_is_not_reused(self):
        instances = []

        class FakeClient:
            def __init__(self):
                self.login_args = None
                instances.append(self)

            def load_settings(self, path):
                pass

            def account_info(self):
                return SimpleNamespace(username="different_user")

            def login(self, username, password):
                self.login_args = (username, password)

            def dump_settings(self, path):
                pass

        with tempfile.TemporaryDirectory() as temp_dir:
            uploader = InstagramUploader()
            uploader.session_file = Path(temp_dir) / "session.json"
            uploader.session_file.write_text("saved session", encoding="utf-8")
            with patch.dict(sys.modules, {"instagrapi": SimpleNamespace(Client=FakeClient)}):
                uploader.get_client(password="secret")

        self.assertEqual(len(instances), 2)
        self.assertIsNone(instances[0].login_args)
        self.assertEqual(instances[1].login_args, ("DanielYoon", "secret"))

    def test_outdated_instagram_login_error_has_actionable_message(self):
        class FakeClient:
            def login(self, username, password):
                raise RuntimeError(
                    "Your version of Instagram is out of date. Please upgrade your app to log in to Instagram."
                )

        with tempfile.TemporaryDirectory() as temp_dir:
            uploader = InstagramUploader()
            uploader.session_file = Path(temp_dir) / "session.json"
            with patch.dict(sys.modules, {"instagrapi": SimpleNamespace(Client=FakeClient)}):
                with self.assertRaisesRegex(RuntimeError, "공식 Instagram 앱을 최신 버전으로 업데이트"):
                    uploader.get_client(password="secret")

    def test_outdated_error_while_checking_saved_session_is_not_hidden(self):
        class FakeClient:
            def load_settings(self, path):
                pass

            def account_info(self):
                raise RuntimeError(
                    "Your version of Instagram is out of date. Please upgrade your app to log in to Instagram."
                )

            def get_timeline_feed(self):
                raise RuntimeError(
                    "Your version of Instagram is out of date. Please upgrade your app to log in to Instagram."
                )

        with tempfile.TemporaryDirectory() as temp_dir:
            uploader = InstagramUploader()
            uploader.session_file = Path(temp_dir) / "session.json"
            uploader.session_file.write_text("saved session", encoding="utf-8")
            with patch.dict(sys.modules, {"instagrapi": SimpleNamespace(Client=FakeClient)}):
                with self.assertRaisesRegex(RuntimeError, "공식 Instagram 앱을 최신 버전으로 업데이트"):
                    uploader.get_client()

    def test_saved_session_falls_back_to_previous_check_if_account_lookup_is_rejected(self):
        class FakeClient:
            def __init__(self):
                self.timeline_checked = False

            def load_settings(self, path):
                pass

            def account_info(self):
                raise RuntimeError(
                    "Your version of Instagram is out of date. Please upgrade your app to log in to Instagram."
                )

            def get_timeline_feed(self):
                self.timeline_checked = True

        with tempfile.TemporaryDirectory() as temp_dir:
            uploader = InstagramUploader()
            uploader.session_file = Path(temp_dir) / "session.json"
            uploader.session_file.write_text("saved session", encoding="utf-8")
            with patch.dict(sys.modules, {"instagrapi": SimpleNamespace(Client=FakeClient)}):
                client = uploader.get_client()

        self.assertTrue(client.timeline_checked)

    def test_login_required_session_starts_fresh_login(self):
        instances = []

        class FakeClient:
            def __init__(self):
                self.login_args = None
                instances.append(self)

            def load_settings(self, path):
                pass

            def account_info(self):
                raise RuntimeError("login_required")

            def login(self, username, password):
                self.login_args = (username, password)

            def dump_settings(self, path):
                pass

        with tempfile.TemporaryDirectory() as temp_dir:
            uploader = InstagramUploader()
            uploader.session_file = Path(temp_dir) / "session.json"
            uploader.session_file.write_text("saved session", encoding="utf-8")
            with patch.dict(sys.modules, {"instagrapi": SimpleNamespace(Client=FakeClient)}):
                uploader.get_client(password="secret")

        self.assertEqual(len(instances), 2)
        self.assertIsNone(instances[0].login_args)
        self.assertEqual(instances[1].login_args, ("DanielYoon", "secret"))

    def test_expired_session_without_password_requests_reauthentication(self):
        class FakeClient:
            def load_settings(self, path):
                pass

            def account_info(self):
                raise RuntimeError("login_required")

        with tempfile.TemporaryDirectory() as temp_dir:
            uploader = InstagramUploader()
            uploader.session_file = Path(temp_dir) / "session.json"
            uploader.session_file.write_text("saved session", encoding="utf-8")
            with patch.dict(sys.modules, {"instagrapi": SimpleNamespace(Client=FakeClient)}):
                with patch.dict(os.environ, {"INSTAGRAM_PASSWORD": ""}):
                    with self.assertRaisesRegex(ValueError, "저장된 Instagram 로그인 세션이 만료되었습니다"):
                        uploader.get_client()

    def test_outdated_error_during_upload_has_actionable_message(self):
        class FakeClient:
            def clip_upload(self, **kwargs):
                raise RuntimeError(
                    "Your version of Instagram is out of date. Please upgrade your app to log in to Instagram."
                )

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = Path(temp_dir) / "video.mp4"
            video_path.write_bytes(b"video")
            uploader = InstagramUploader()
            with patch.object(uploader, "get_client", return_value=FakeClient()):
                with self.assertRaisesRegex(RuntimeError, "공식 Instagram 앱을 최신 버전으로 업데이트"):
                    uploader.upload_reels(str(video_path), caption="caption")


class YouTubeThumbnailUploadTests(unittest.TestCase):
    def test_selected_thumbnail_is_set_only_after_video_processing_succeeds(self):
        events = []
        processing_statuses = iter(["processing", "succeeded"])

        class FakeRequest:
            def next_chunk(self):
                return None, {"id": "video-id"}

            def execute(self):
                events.append(("thumbnail_set", None))
                return {}

        class FakeVideos:
            def insert(self, **kwargs):
                return FakeRequest()

            def list(self, **kwargs):
                class ProcessingRequest:
                    def execute(self):
                        status = next(processing_statuses)
                        events.append(("processing", status))
                        return {"items": [{"processingDetails": {"processingStatus": status}}]}

                return ProcessingRequest()

        class FakeThumbnails:
            def set(self, videoId, media_body):
                events.append(("thumbnail_set", media_body))
                return FakeRequest()

        class FakeService:
            def videos(self):
                return FakeVideos()

            def thumbnails(self):
                return FakeThumbnails()

        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = Path(temp_dir) / "video.mp4"
            thumbnail_path = Path(temp_dir) / "custom.jpg"
            video_path.write_bytes(b"video")
            thumbnail_path.write_bytes(b"thumbnail")
            uploader = YouTubeUploader()

            with (
                patch.object(uploader, "get_service", return_value=FakeService()),
                patch("googleapiclient.http.MediaFileUpload", side_effect=lambda path, **kwargs: path),
                patch("social_uploader.time.sleep"),
            ):
                result = uploader.upload_shorts(
                    video_path=str(video_path),
                    title="Test",
                    thumbnail_path=str(thumbnail_path),
                )

        self.assertTrue(result["thumbnail_uploaded"])
        self.assertEqual(events[:2], [("processing", "processing"), ("processing", "succeeded")])
        self.assertEqual(events[2], ("thumbnail_set", str(thumbnail_path)))

    def test_missing_selected_thumbnail_fails_before_video_upload(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            video_path = Path(temp_dir) / "video.mp4"
            video_path.write_bytes(b"video")
            uploader = YouTubeUploader()

            with patch.object(uploader, "get_service") as get_service:
                with self.assertRaisesRegex(FileNotFoundError, "선택한 YouTube 썸네일 파일이 없습니다"):
                    uploader.upload_shorts(
                        video_path=str(video_path),
                        title="Test",
                        thumbnail_path=str(Path(temp_dir) / "missing.jpg"),
                    )

        get_service.assert_not_called()
