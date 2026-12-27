# -*- coding: utf-8 -*-
"""
thumbnail_maker.py
쇼핑 쇼츠용 고화질 9:16 공식 기본 썸네일 템플릿 모듈 (Official Default Template)
[표준 디자인 규격]
1. 폰트: 간판체 볼드 - Black Han Sans (검은고딕)
2. 컬러: 1줄(위) 형광 녹색(#00FF66), 2줄(아래) 형광 핑크(#FF1493)
3. 레이아웃: start_y=140, 문구 자동 줄바꿈 및 1000px 안전 폭, 굵은 블랙 외곽선(8px)
4. 캔버스: 1080x1920 (9:16) 풀스크린 꽉 채움 (상하 흰색/검은색 레터박스 여백 자동 감지 및 제거)
5. 텍스트 정제: 불필요한 메타 라벨('메인 카피:', '서브 카피:', '**' 등) 및 테두리 박스 완전 배제
6. 저장: '섬네일.jpg'(YouTube 2MB 이하 규격 최적화) 및 'assets/custom_thumbnail.jpg'
"""

import os
import re
import glob
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# 간판체(초굵은 폰트) 우선 적용: Black Han Sans(검은고딕) -> 맑은고딕 볼드
LOCAL_SIGN_FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts", "BlackHanSans-Regular.ttf")
if os.path.exists(LOCAL_SIGN_FONT):
    FONT_PATH = LOCAL_SIGN_FONT
elif os.path.exists("C:/Windows/Fonts/malgunbd.ttf"):
    FONT_PATH = "C:/Windows/Fonts/malgunbd.ttf"
else:
    FONT_PATH = "C:/Windows/Fonts/malgun.ttf"


def _trim_letterbox_margins(image: Image.Image) -> Image.Image:
    """이미지 상하/좌우에 존재하는 불필요한 단색 여백(흰색/검은색 패딩 박스)을 감지하여 완전 제거"""
    try:
        import numpy as np
        rgb_im = image.convert("RGB")
        arr = np.array(rgb_im)
        h, w, _ = arr.shape

        # 상하 단색 여백 감지 (행별 평균 및 표준편차)
        row_means = np.mean(arr, axis=(1, 2))
        row_stds = np.std(arr, axis=(1, 2))
        is_row_margin = ((row_means > 238) | (row_means < 18)) & (row_stds < 14)

        top = 0
        while top < h and is_row_margin[top]:
            top += 1

        bottom = h - 1
        while bottom > top and is_row_margin[bottom]:
            bottom -= 1

        # 좌우 단색 여백 감지 (열별 평균 및 표준편차)
        col_means = np.mean(arr, axis=(0, 2))
        col_stds = np.std(arr, axis=(0, 2))
        is_col_margin = ((col_means > 238) | (col_means < 18)) & (col_stds < 14)

        left = 0
        while left < w and is_col_margin[left]:
            left += 1

        right = w - 1
        while right > left and is_col_margin[right]:
            right -= 1

        # 유의미한 여백이 감지된 경우에만 안전하게 크롭
        if top > 10 or bottom < h - 10 or left > 10 or right < w - 10:
            crop_box = (
                max(0, left),
                max(0, top),
                min(w, right + 1),
                min(h, bottom + 1)
            )
            trimmed = image.crop(crop_box)
            print(f"[*] 불필요한 여백 박스 제거 완료: {image.size} -> {trimmed.size}")
            return trimmed
    except Exception as e:
        print(f"[!] 여백 감지 생략: {e}")

    return image


def _crop_and_resize_9_16(image: Image.Image, target_w=1080, target_h=1920) -> Image.Image:
    """상하 여백 박스 제거 후 9:16 (1080x1920) 꽉 찬 풀이미지(Full Image)로 중앙 크롭 및 리사이징"""
    # 1. 흰색/검정색 레터박스 여백이 있으면 먼저 완전 제거
    image = _trim_letterbox_margins(image)

    w, h = image.size
    target_ratio = target_w / target_h
    current_ratio = w / h

    if current_ratio > target_ratio:
        # 가로가 더 넓음 -> 좌우 중앙 크롭
        new_w = int(h * target_ratio)
        offset = (w - new_w) // 2
        image = image.crop((offset, 0, offset + new_w, h))
    else:
        # 세로가 더 길거나 가로가 좁음 -> 상하 중앙 크롭
        new_h = int(w / target_ratio)
        offset = (h - new_h) // 2
        image = image.crop((0, offset, w, offset + new_h))

    # 1080x1920 캔버스에 여백 전혀 없이 100% 꽉 채운 풀이미지로 리사이즈
    return image.resize((target_w, target_h), Image.Resampling.LANCZOS)


def is_prompt_or_direction_line(line: str) -> bool:
    """프롬프트, 연출 지시문, 비주얼 메모 등 썸네일 카피가 아닌 지시어 라인 필터링"""
    if not line:
        return True
    t = line.strip()

    # 1. 괄호로 전체가 감싸진 연출 지시문: (조약돌 3종 실물 팩샷 중앙 배치), [메인 컷], <프롬프트> 등
    if re.match(r'^[\(\[\{<].*?[\)\]\}>]$', t):
        return True

    # 2. 이미지 생성/촬영/연출 관련 지시 키워드 필터링
    direction_keywords = [
        "팩샷", "중앙배치", "중앙 배치", "연출", "지시문", "프롬프트",
        "비주얼", "카메라", "촬영", "누끼", "구도", "앵글", "배경",
        "클로즈업", "풀샷", "바스트샷", "실물 팩샷", "제품 팩샷", "이미지 생성",
        "실물 배치", "3종 실물", "컷1", "컷2", "컷3", "컷4", "컷5", "컷6",
        "cut1", "cut2", "cut3", "cut4", "cut5", "cut6", "hook", "hero"
    ]
    for kw in direction_keywords:
        if kw in t.lower() or kw in t:
            return True
    return False


def clean_thumbnail_line(line: str) -> str:
    """
    썸네일 카피 정제:
    - '1회용', '3초만에' 등 유의미한 첫 단어 숫자는 100% 보존
    - 불필요한 연출 지시문/프롬프트 배제
    - 마크다운 불릿(-, *, •) 및 리스트 번호(1., 2), [1] 등)만 안전 제거
    - '메인 카피:', '서브 카피:' 등 레이블 접두사 및 따옴표 완전 제거
    """
    if not line:
        return ""
    text = line.strip()

    # 0. 연출 지시문/프롬프트 라인 완전 제외
    if is_prompt_or_direction_line(text):
        return ""

    # 1. 양쪽 감싼 따옴표 선제거 ("1회용 핫팩..." -> 1회용 핫팩...)
    text = text.strip(' "\'“”‘’')

    # 2. 마크다운 리스트 불릿 기호 제거 (-, *, • 등)
    text = re.sub(r'^[\s\-\*•]+\s*', '', text)

    # 3. 리스트 순번 번호 제거 (1., 2), 1:, [1] 등 뒤에 구분 기호가 있는 번호만 안전하게 제거)
    # ※ 주의: '1회용', '3초만에' 등 뒤에 한글이나 일반 문자가 바로 오는 경우 절대 제거하지 않음!
    text = re.sub(r'^(?:(?:\d+|[A-Za-z])[\.\)\:\-–]|\[\d+\])\s+', '', text)

    # 4. 볼드/이탤릭 마크다운 기호 제거 (**카피** -> 카피)
    text = re.sub(r'\*\*', '', text)
    text = re.sub(r'__', '', text)

    # 5. 불필요한 레이블 접두사 제거 (메인카피, 서브카피, 헤드라인, 옵션 등)
    prefix_pattern = r'^(?:메인\s*카피|서브\s*카피|메인|서브|헤드라인|타이틀|후킹\s*카피|썸네일\s*카피|추천\s*카피|옵션\s*[A-Za-z0-9]+)\s*[:\-–\=]\s*'
    text = re.sub(prefix_pattern, '', text, flags=re.IGNORECASE).strip()

    # 6. 잔여 앞뒤 특수문자 및 따옴표 정제
    text = text.strip(' "\'“”‘’#`*:-\t')
    return text


def extract_thumbnail_copy(project_folder: str) -> str:
    """publish_kit.md 또는 script.md에서 썸네일 카피 텍스트 추출 (메타 라벨 및 연출 지시문 자동 배제)"""
    pub_path = os.path.join(project_folder, "publish_kit.md")
    lines = []
    if os.path.exists(pub_path):
        try:
            with open(pub_path, "r", encoding="utf-8") as f:
                content = f.read()
            m = re.search(r'#{1,4}\s*.*?(?:썸네일|카피|thumbnail).*?\n(.*?)(?=#{1,4}|\Z)', content, re.DOTALL | re.IGNORECASE)
            if m:
                for l in m.group(1).splitlines():
                    cleaned = clean_thumbnail_line(l)
                    if cleaned and not is_prompt_or_direction_line(cleaned):
                        lines.append(cleaned)

            if len(lines) >= 2:
                return "\n".join(lines[:2])
            elif len(lines) == 1:
                # 썸네일 카피가 1줄뿐이면 제목 옵션에서 서브 카피 후보 추출
                m_t = re.search(r'#{1,4}\s*.*?(?:제목|title).*?\n(.*?)(?=#{1,4}|\Z)', content, re.DOTALL | re.IGNORECASE)
                if m_t:
                    for l in m_t.group(1).splitlines():
                        c_t = clean_thumbnail_line(l)
                        if c_t and c_t != lines[0] and not is_prompt_or_direction_line(c_t):
                            sub_parts = re.split(r'[!?,~–—|]', c_t)
                            for sp in sub_parts:
                                sp_clean = sp.strip()
                                if 4 <= len(sp_clean) <= 24 and sp_clean != lines[0]:
                                    lines.append(sp_clean)
                                    break
                        if len(lines) >= 2:
                            break
                return "\n".join(lines[:2])

            # 제목 옵션에서 첫 번째 추출
            m_t = re.search(r'#{1,4}\s*.*?(?:제목|title).*?\n(.*?)(?=#{1,4}|\Z)', content, re.DOTALL | re.IGNORECASE)
            if m_t:
                raw_lines = [clean_thumbnail_line(l) for l in m_t.group(1).splitlines()]
                lines = [l for l in raw_lines if l and not is_prompt_or_direction_line(l)]
                if lines:
                    return lines[0]
        except Exception as e:
            print(f"[!] 썸네일 카피 추출 실패: {e}")

    # 대본 첫 줄 폴백
    s_path = os.path.join(project_folder, "script.md")
    if os.path.exists(s_path):
        try:
            with open(s_path, "r", encoding="utf-8") as f:
                s_lines = [clean_thumbnail_line(l) for l in f.read().splitlines() if l.strip()]
                if s_lines:
                    return s_lines[0]
        except Exception:
            pass

    folder_name = os.path.basename(project_folder)
    clean_name = re.sub(r'^\d+[\-_]?', '', folder_name).strip() or folder_name
    return f"{clean_name} 솔직 후기!\n이거 진짜 물건이네"


def _wrap_thumbnail_line(text, draw, font, max_width, stroke_width):
    lines = []
    current = ""
    for char in text.strip():
        candidate = current + char
        bbox = draw.textbbox((0, 0), candidate, font=font, stroke_width=stroke_width)
        if current and bbox[2] - bbox[0] > max_width:
            split_at = current.rfind(" ")
            if split_at >= 0:
                lines.append(current[:split_at].rstrip())
                current = (current[split_at + 1:] + char).lstrip()
            else:
                lines.append(current.rstrip())
                current = char
        else:
            current = candidate
    if current.strip():
        lines.append(current.strip())
    return lines


def _fit_thumbnail_text(copy_text, draw):
    raw_lines = [clean_thumbnail_line(line) for line in copy_text.splitlines()]
    raw_lines = [line for line in raw_lines if line]
    colors = ["#00FF66", "#FF1493"]
    max_width = 1000
    max_height = 600
    line_gap = 18
    stroke_width = 8

    for size in range(128, 31, -2):
        try:
            font = ImageFont.truetype(FONT_PATH, size)
        except Exception:
            font = ImageFont.load_default()
            break

        layout = []
        for idx, text in enumerate(raw_lines):
            color = colors[idx] if idx < len(colors) else "#FFFFFF"
            for line in _wrap_thumbnail_line(text, draw, font, max_width, stroke_width):
                bbox = draw.textbbox((0, 0), line, font=font, stroke_width=stroke_width)
                layout.append((line, color, bbox))

        total_height = sum(bbox[3] - bbox[1] for _, _, bbox in layout)
        total_height += max(0, len(layout) - 1) * line_gap
        if total_height <= max_height:
            return font, layout, line_gap

    layout = []
    for idx, text in enumerate(raw_lines):
        color = colors[idx] if idx < len(colors) else "#FFFFFF"
        for line in _wrap_thumbnail_line(text, draw, font, max_width, stroke_width):
            bbox = draw.textbbox((0, 0), line, font=font, stroke_width=stroke_width)
            layout.append((line, color, bbox))
    return font, layout, line_gap


def find_best_background_image(project_folder: str) -> str | None:
    """썸네일 배경으로 사용할 최적의 이미지 탐색"""
    # 01_Cut1_Hook.jpg 등 패턴 탐색
    cut1_patterns = glob.glob(os.path.join(project_folder, "assets", "*01_Cut1*.jpg")) + glob.glob(os.path.join(project_folder, "assets", "*01_Cut1*.png"))
    if cut1_patterns and os.path.exists(cut1_patterns[0]):
        return cut1_patterns[0]

    cands = [
        os.path.join(project_folder, "assets", "cut1_9_16.jpg"),
        os.path.join(project_folder, "assets", "ref_cut1.png"),
        os.path.join(project_folder, "assets", "ref_cut1.jpg"),
        os.path.join(project_folder, "cut1_9_16.jpg"),
        os.path.join(project_folder, "assets", "cut2_9_16.jpg"),
    ]
    for c in cands:
        if os.path.exists(c):
            return c

    # assets 폴더 내 첫 번째 jpg/png
    assets_dir = os.path.join(project_folder, "assets")
    if os.path.exists(assets_dir):
        for f in os.listdir(assets_dir):
            if f.lower().endswith((".jpg", ".png", ".jpeg", ".webp")) and "custom_thumb" not in f and "섬네일" not in f:
                return os.path.join(assets_dir, f)

    return None


def generate_shorts_thumbnail(
    project_folder: str,
    copy_text: str = None,
    bg_image_path: str = None,
    badge_label: str = None
) -> str:
    """
    고화질 9:16 유튜브 쇼츠 썸네일 자동 합성 생성
    - 박스 및 추천템 배지 완전 제거
    - 메인/서브 카피 자동 줄바꿈 및 화면 크기에 맞춘 큰 글씨
    """
    if not copy_text:
        copy_text = extract_thumbnail_copy(project_folder)

    # 1. 배경 이미지 로드
    if not bg_image_path or not os.path.exists(bg_image_path):
        bg_image_path = find_best_background_image(project_folder)

    if bg_image_path and os.path.exists(bg_image_path):
        try:
            base_img = Image.open(bg_image_path).convert("RGBA")
        except Exception:
            base_img = Image.new("RGBA", (1080, 1920), color=(20, 20, 30, 255))
    else:
        base_img = Image.new("RGBA", (1080, 1920), color=(20, 20, 30, 255))

    # 9:16 비율 크롭 및 리사이징 (1080x1920)
    bg = _crop_and_resize_9_16(base_img, 1080, 1920)

    # 2. 상단 텍스트 가독성을 위한 은은한 비네팅 그라데이션 레이어
    overlay = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    draw_overlay = ImageDraw.Draw(overlay)
    for y in range(760):
        alpha = int(110 * (1.0 - (y / 760) ** 1.3))
        if alpha > 0:
            draw_overlay.line([(0, y), (1080, y)], fill=(0, 0, 0, alpha))
    bg = Image.alpha_composite(bg, overlay)

    # 3. 텍스트 자동 줄바꿈 및 크기 계산
    draw = ImageDraw.Draw(bg)
    font_main, text_layout, line_gap = _fit_thumbnail_text(copy_text, draw)

    # 4. 텍스트 렌더링
    start_y = 140
    cur_y = start_y
    for line, text_color, line_bb in text_layout:
        w = line_bb[2] - line_bb[0]
        x = (1080 - w) // 2 - line_bb[0]
        draw_y = cur_y - line_bb[1]

        # 입체 블랙 섀도우 (시인성 극대화)
        draw.text(
            (x + 5, draw_y + 6),
            line,
            font=font_main,
            fill="#000000",
            stroke_width=6,
            stroke_fill="#000000"
        )
        # 간판체 메인 텍스트 (형광 녹색/형광 핑크 + 진한 블랙 외곽선)
        draw.text(
            (x, draw_y),
            line,
            font=font_main,
            fill=text_color,
            stroke_width=8,
            stroke_fill="#000000"
        )
        cur_y += line_bb[3] - line_bb[1] + line_gap

    # 5. 최종 이미지 저장 (YouTube 2MB 규격 완벽 호환 단일 고화질 JPEG 저장)
    # 중복 저장 방지: 최상위 '섬네일.jpg' 단일 파일로 관리하며 assets/ 내 중복 파일 및 .png 파일 자동 제거
    final_rgb = bg.convert("RGB")
    out_root = os.path.join(project_folder, "섬네일.jpg")
    final_rgb.save(out_root, "JPEG", quality=92, optimize=True)

    # 이전 중복 생성된 불필요한 .png 및 assets/custom_thumbnail.* 파일 자동 정리
    assets_dir = os.path.join(project_folder, "assets")
    for redundant_file in [
        os.path.join(project_folder, "섬네일.png"),
        os.path.join(assets_dir, "custom_thumbnail.png"),
        os.path.join(assets_dir, "custom_thumbnail.jpg")
    ]:
        if os.path.exists(redundant_file):
            try:
                os.remove(redundant_file)
            except Exception:
                pass

    print(f"[+] 썸네일 단일 생성 완료: {out_root} ({os.path.getsize(out_root):,} bytes)")
    return out_root


if __name__ == "__main__":
    import sys
    target = sys.argv[1] if len(sys.argv) > 1 else "outputs/261115_신일EMF싱글매트"
    generate_shorts_thumbnail(target)
