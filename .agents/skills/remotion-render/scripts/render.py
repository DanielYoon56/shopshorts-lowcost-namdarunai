import os
import sys
import json
import math
import glob
import subprocess
import shutil
import re

FPS = 30

# 프로젝트 루트 및 리모션 디렉토리 설정
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "..", ".."))
REMOTION_DIR = os.path.join(PROJECT_ROOT, "my-video")
OUTPUTS_DIR = os.path.join(PROJECT_ROOT, "outputs")

def has_audio_stream(file_path):
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=codec_name",
        "-of", "default=noprint_wrappers=1:nokey=1",
        file_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return len(result.stdout.strip()) > 0
    except Exception:
        # ffprobe 에러 발생 시 오디오가 있는 것으로 가정하고 최적화를 진행하도록 함
        return True

def is_all_keyframes(file_path):
    # 전체 비디오 프레임 수 카운트
    cmd_all = [
        "ffprobe", "-v", "error",
        "-count_frames", "-select_streams", "v:0",
        "-show_entries", "stream=nb_read_frames",
        "-of", "default=nokey=1:noprint_wrappers=1",
        file_path
    ]
    # 키프레임(I-frame) 수 카운트
    cmd_key = [
        "ffprobe", "-v", "error",
        "-skip_frame", "nokey", "-count_frames", "-select_streams", "v:0",
        "-show_entries", "stream=nb_read_frames",
        "-of", "default=nokey=1:noprint_wrappers=1",
        file_path
    ]
    try:
        res_all = subprocess.run(cmd_all, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        res_key = subprocess.run(cmd_key, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        
        all_frames = int(res_all.stdout.strip())
        key_frames = int(res_key.stdout.strip())
        return all_frames == key_frames
    except Exception:
        return False

def validate_render_output(file_path):
    if not os.path.isfile(file_path) or os.path.getsize(file_path) == 0:
        return False, "출력 파일이 없거나 비어 있습니다."

    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type,width,height",
        "-of", "json",
        file_path
    ]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        probe = json.loads(result.stdout)
        duration = float(probe.get("format", {}).get("duration", 0))
    except (OSError, subprocess.CalledProcessError, TypeError, ValueError) as e:
        return False, f"ffprobe 결과를 확인할 수 없습니다: {e}"

    video_streams = [
        stream for stream in probe.get("streams", [])
        if stream.get("codec_type") == "video"
    ]
    if duration <= 0 or not video_streams:
        return False, "유효한 재생 시간 또는 비디오 스트림이 없습니다."

    video = video_streams[0]
    if video.get("width") != 1080 or video.get("height") != 1920:
        return False, "출력 영상이 예상 해상도(1080x1920)가 아닙니다."

    return True, ""

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    folder_path = None

    # 1. 인자 처리
    if len(sys.argv) >= 2:
        arg_path = sys.argv[1]
        # 입력한 경로가 그대로 존재하는 경우
        if os.path.exists(arg_path):
            folder_path = os.path.abspath(arg_path)
        # outputs/<arg_path> 형태로 존재하는 경우
        elif os.path.exists(os.path.join(OUTPUTS_DIR, arg_path)):
            folder_path = os.path.abspath(os.path.join(OUTPUTS_DIR, arg_path))
        else:
            print(f"에러: 지정한 폴더를 찾을 수 없습니다: {arg_path}")
            return 1
    else:
        # 인자가 없는 경우, outputs/ 디렉토리 내의 하위 폴더 자동 스캔
        if not os.path.exists(OUTPUTS_DIR):
            print("에러: outputs 디렉토리가 존재하지 않습니다.")
            return 1
            
        subdirs = [os.path.join(OUTPUTS_DIR, d) for d in os.listdir(OUTPUTS_DIR) if os.path.isdir(os.path.join(OUTPUTS_DIR, d))]
        
        # scene_data.json 파일은 존재하고 output.mp4 파일은 존재하지 않는 폴더 목록 필터링
        target_dirs = []
        for sd in subdirs:
            has_scene_data = os.path.exists(os.path.join(sd, "scene_data.json"))
            has_output = os.path.exists(os.path.join(sd, "output.mp4"))
            if has_scene_data and not has_output:
                target_dirs.append(sd)
                
        if not target_dirs:
            # 만약 조건에 맞는 폴더가 없다면, 그냥 outputs 폴더 내에서 가장 최근에 수정된 폴더를 탐색
            if subdirs:
                subdirs.sort(key=lambda x: os.path.getmtime(x), reverse=True)
                folder_path = subdirs[0]
                print(f"[*] 미처리 폴더가 없어 가장 최근 수정된 폴더를 선택했습니다: {folder_path}")
            else:
                print("사용법: python3 render.py <폴더경로>")
                print("또는 outputs/ 폴더 내에 하위 폴더와 scene_data.json 파일을 생성한 후 인자 없이 실행하세요.")
                return 1
        else:
            # 미처리 폴더 중 가장 최근 수정된 폴더 선택
            target_dirs.sort(key=lambda x: os.path.getmtime(x), reverse=True)
            folder_path = target_dirs[0]
            print(f"[*] 자동으로 렌더링할 최신 미처리 폴더를 탐색했습니다: {folder_path}")

    # 2. 필수 파일 확인
    scene_data_path = os.path.join(folder_path, "scene_data.json")
    if not os.path.exists(scene_data_path):
        print(f"에러: {folder_path} 내에 scene_data.json 파일이 없습니다.")
        return 1

    print(f"[*] 렌더링 시작 대상 폴더: {folder_path}")

    # 3. scene_data.json 파싱 및 총 재생 길이 계산
    with open(scene_data_path, "r", encoding="utf-8") as f:
        try:
            scene_data = json.load(f)
        except Exception as e:
            print(f"에러: scene_data.json 파싱 실패 - {e}")
            return 1

    if not isinstance(scene_data, list) or len(scene_data) == 0:
        print("에러: scene_data.json 형식이 올바르지 않거나 비어 있습니다.")
        return 1

    # 마지막 씬의 end 시간을 기준으로 비디오 프레임 수 계산
    try:
        max_end_time = max(scene.get("end", 0.0) for scene in scene_data)
    except Exception as e:
        print(f"에러: 씬 데이터에서 시간 파싱 중 에러 발생 - {e}")
        return 1

    duration_in_frames = int(math.ceil(max_end_time * FPS))
    # 오버헤드를 막기 위한 최소 1프레임 보장
    duration_in_frames = max(1, duration_in_frames)

    # 4. 비디오 트랜스코딩 최적화
    print("PROGRESS:0.03|비디오 파일 최적화 및 메타데이터 검사 중...", flush=True)
    print("[*] 비디오 파일 최적화 검사 중...")
    folder_name = os.path.basename(folder_path)
    disable_audio = (folder_name == "260823_shorts" or "--no-audio" in sys.argv)
    
    # 6개 컷 비디오 검색 (cut1.mp4 ~ cut6.mp4 / 01_Cut1.mp4 등)
    cut_videos_info = []
    for i in range(1, 7):
        possible_patterns = [
            f"cut{i}.mp4", f"cut_{i}.mp4", f"Cut{i}.mp4", f"0{i}_Cut{i}.mp4",
            f"cut{i}.mov", f"0{i}_Cut{i}.mov"
        ]
        found_name = None
        for name in possible_patterns:
            p = os.path.join(folder_path, name)
            if os.path.exists(p):
                found_name = name
                # H264 GOP=1 CFR 30fps 트랜스코딩 최적화
                if not is_all_keyframes(p):
                    temp_p = os.path.join(folder_path, f"temp_{name}")
                    try:
                        cmd = [
                            "ffmpeg", "-i", p, "-c:v", "libx264", "-pix_fmt", "yuv420p",
                            "-profile:v", "high", "-level:v", "4.0", "-g", "1",
                            "-movflags", "+faststart", "-r", str(FPS), "-vsync", "cfr",
                            "-an", temp_p, "-y"
                        ]
                        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                        os.replace(temp_p, p)
                        print(f"[+] {name} 최적화 완료 (H264 CFR 30fps + GOP=1)")
                    except Exception as e:
                        if os.path.exists(temp_p):
                            os.remove(temp_p)
                break
        img_name = None
        for img_cand in [f"0{i}_Cut{i}*.jpg", f"0{i}_Cut{i}*.png", f"cut{i}_9_16.jpg", f"cut{i}.jpg"]:
            matches = glob.glob(os.path.join(folder_path, "assets", img_cand))
            if matches:
                img_name = os.path.basename(matches[0])
                break
        cut_videos_info.append({
            "cutIndex": i,
            "hasVideo": bool(found_name),
            "fileName": found_name,
            "imageFileName": img_name
        })

    has_cut_video_clips = any(c["hasVideo"] for c in cut_videos_info)
    has_cut_images = any(bool(c.get("imageFileName")) for c in cut_videos_info)

    # 1. 컷 비디오 클립이 있는 경우 우선 적용
    has_cut_sequence = has_cut_video_clips
    if has_cut_sequence:
        print(f"[*] 6컷 AI 비디오 시퀀스 모드 감지됨 ({sum(1 for c in cut_videos_info if c['hasVideo'])}/6개 컷 클립 적용)")

    # 단일 배경 비디오 파일 검색 (6컷 비디오 클립이 없는 경우 탐색)
    video_extensions = ["mp4", "mov", "mkv", "webm", "avi"]
    single_video_file = None
    single_video_path = None
    
    if not has_cut_sequence:
        for ext in video_extensions:
            p = os.path.join(folder_path, f"video.{ext}")
            if os.path.exists(p):
                single_video_file = f"video.{ext}"
                single_video_path = p
                break
                
        if not single_video_path:
            cand_videos = glob.glob(os.path.join(folder_path, "*.mp4")) + glob.glob(os.path.join(folder_path, "*.mov"))
            cand_videos = [
                v for v in cand_videos 
                if os.path.basename(v) != "output.mp4" 
                and not os.path.basename(v).startswith("scene") 
                and not os.path.basename(v).lower().startswith("cut") 
                and not re.match(r'0\d_Cut', os.path.basename(v))
                and not "temp" in v
            ]
            if cand_videos:
                single_video_path = cand_videos[0]
                single_video_file = os.path.basename(single_video_path)
                print(f"[*] 단일 배경 비디오 감지됨: {single_video_file}")

    # 2. 단일 비디오가 없고 6컷 AI 에셋 이미지가 있는 경우 6컷 시퀀스 모드 활성화
    if not single_video_path and has_cut_images:
        has_cut_sequence = True
        print("[*] 6컷 AI 에셋 이미지 시퀀스 모드 활성화 (크로스페이드 디졸브 및 켄 번스 무빙 적용)")

    if single_video_path:
        # 단일 비디오 최적화 진행
        video_filename = single_video_file
        ext = single_video_file.split(".")[-1]
        orig_filename = f"video.orig.{ext}"
        orig_path = os.path.join(folder_path, orig_filename)
        temp_video_path = os.path.join(folder_path, f"video.transcode_temp.{ext}")
        
        # 오디오를 사용해야 하는데 이미 오디오가 제거된 비디오만 있다면 백업본에서 롤백
        if disable_audio and os.path.exists(orig_path):
            if not has_audio_stream(single_video_path):
                print(f"[*] 오디오 복원을 위해 백업 파일({orig_filename})에서 원본을 롤백합니다.")
                shutil.copy2(orig_path, single_video_path)
                
        needs_transcode = (
            not is_all_keyframes(single_video_path) 
            or (not disable_audio and has_audio_stream(single_video_path))
            or (disable_audio and not has_audio_stream(single_video_path))
        )
        
        if needs_transcode:
            print(f"[*] {video_filename} 최적화 및 GOP=1 변환 진행 중...")
            try:
                # 최초의 원본 상태를 보존하기 위해 백업이 없을 때만 백업 복사
                if not os.path.exists(orig_path):
                    shutil.copy2(single_video_path, orig_path)
                    print(f"[*] 원본 백업 파일 생성 완료: {orig_filename}")

                cmd = [
                    "ffmpeg", "-i", single_video_path,
                    "-c:v", "libx264",
                    "-pix_fmt", "yuv420p",
                    "-profile:v", "high",
                    "-level:v", "4.0",
                    "-g", "1",  # 모든 프레임을 키프레임으로 강제 적용
                    "-movflags", "+faststart",
                    "-r", str(FPS),
                    "-vsync", "cfr"
                ]
                if not disable_audio:
                    cmd.append("-an")  # 오디오 스트림 제거
                    audio_state = "Muted"
                else:
                    cmd.extend(["-c:a", "aac"])  # 오디오 스트림 유지
                    audio_state = "Audio Retained"
                    
                cmd.extend([temp_video_path, "-y"])
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                os.replace(temp_video_path, single_video_path)
                print(f"[+] {video_filename} 최적화 완료 (H264 CFR 30fps + GOP=1 + {audio_state})")
            except Exception as e:
                print(f"[!] {video_filename} 최적화 실패: {e}")
                if os.path.exists(temp_video_path):
                    os.remove(temp_video_path)
        else:
            print(f"[*] {video_filename} 이미 최적화되어 있습니다. (건너뜀)")
            
    else:
        # 기존 개별 씬 비디오 트랜스코딩 최적화
        for scene in scene_data:
            scene_id = scene.get("scene_id")
            video_filename = f"scene{scene_id}.mp4"
            orig_filename = f"scene{scene_id}.orig.mp4"
            
            video_path = os.path.join(folder_path, video_filename)
            orig_path = os.path.join(folder_path, orig_filename)
            temp_video_path = os.path.join(folder_path, f"scene{scene_id}.transcode_temp.mp4")
            
            # 오디오를 사용해야 하는데 이미 오디오가 제거된 비디오만 있다면 백업본에서 롤백
            if disable_audio and os.path.exists(orig_path):
                if not has_audio_stream(video_path):
                    print(f"[*] 오디오 복원을 위해 백업 파일({orig_filename})에서 원본을 롤백합니다.")
                    shutil.copy2(orig_path, video_path)
            
            if os.path.exists(video_path):
                needs_transcode = (
                    not is_all_keyframes(video_path)
                    or (not disable_audio and has_audio_stream(video_path))
                    or (disable_audio and not has_audio_stream(video_path))
                )
                
                if needs_transcode:
                    print(f"[*] {video_filename} 최적화 및 GOP=1 변환 진행 중...")
                    try:
                        if not os.path.exists(orig_path):
                            shutil.copy2(video_path, orig_path)
                            print(f"[*] 원본 백업 파일 생성 완료: {orig_filename}")

                        cmd = [
                            "ffmpeg", "-i", video_path,
                            "-c:v", "libx264",
                            "-pix_fmt", "yuv420p",
                            "-profile:v", "high",
                            "-level:v", "4.0",
                            "-g", "1",
                            "-movflags", "+faststart",
                            "-r", str(FPS),
                            "-vsync", "cfr"
                        ]
                        if not disable_audio:
                            cmd.append("-an")
                            audio_state = "Muted"
                        else:
                            cmd.extend(["-c:a", "aac"])
                            audio_state = "Audio Retained"
                            
                        cmd.extend([temp_video_path, "-y"])
                        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                        os.replace(temp_video_path, video_path)
                        print(f"[+] {video_filename} 최적화 완료 (H264 CFR 30fps + GOP=1 + {audio_state})")
                    except Exception as e:
                        print(f"[!] {video_filename} 최적화 실패: {e}")
                        if os.path.exists(temp_video_path):
                            os.remove(temp_video_path)
                else:
                    print(f"[*] {video_filename} 이미 최적화되어 있습니다. (건너뜀)")

    # 5. 임시 props JSON 생성
    folder_name = os.path.basename(folder_path)
    
    # 각 씬별 비디오 파일(scene{id}.mp4) 존재 여부 확인 후 metadata 추가
    for scene in scene_data:
        scene_id = scene.get("scene_id")
        video_file = f"scene{scene_id}.mp4"
        scene["has_video"] = os.path.exists(os.path.join(folder_path, video_file))

    # 오디오 파일 탐색 (1.2배속 표준 음성 우선, 그 외 일반 wav 또는 1.5배속)
    audio_candidates = ["output_1.2x.wav", "output.wav", "output_1.5x.wav"]
    detected_audio_file = None
    for ac in audio_candidates:
        if os.path.exists(os.path.join(folder_path, ac)):
            detected_audio_file = ac
            break
            
    if not detected_audio_file:
        wav_files = glob.glob(os.path.join(folder_path, "*.wav"))
        if wav_files:
            detected_audio_file = os.path.basename(wav_files[0])

    props_data = {
        "folderName": folder_name,
        "sceneData": scene_data,
        "durationInFrames": duration_in_frames
    }
    
    if detected_audio_file:
        props_data["audioFileName"] = detected_audio_file
        print(f"[*] 오디오 파일 감지 및 연결: {detected_audio_file}")
    
    # 260823_shorts 이거나 인수 중 --no-audio가 있는 경우 오디오 비활성화
    if folder_name == "260823_shorts" or "--no-audio" in sys.argv:
        props_data["disableAudio"] = True
        print("[*] 오디오 비활성화 옵션(disableAudio)이 적용되었습니다.")
    
    if single_video_file:
        props_data["videoFileName"] = single_video_file

    if has_cut_sequence:
        props_data["cutVideos"] = cut_videos_info

    # 썸네일 후킹 타이틀 카피 자동 로드 (영상 프레임 0부터 오버레이하여 모바일 쇼츠 썸네일 자동 확보)
    try:
        if PROJECT_ROOT not in sys.path:
            sys.path.insert(0, PROJECT_ROOT)
        from thumbnail_maker import extract_thumbnail_copy
        thumb_copy = extract_thumbnail_copy(folder_path)
        if thumb_copy:
            first_line = thumb_copy.splitlines()[0].strip()
            props_data["thumbnailTitle"] = first_line
            props_data["thumbnailDurationFrames"] = 40
            print(f"[*] 썸네일 후킹 오버레이 적용: '{first_line}'")
    except Exception as e:
        print(f"[!] 썸네일 후킹 타이틀 로드 생략: {e}")

    temp_props_path = os.path.join(folder_path, "temp_props.json")
    with open(temp_props_path, "w", encoding="utf-8") as f:
        json.dump(props_data, f, ensure_ascii=False, indent=2)

    active_props_path = os.path.join(REMOTION_DIR, "src", "active_props.json")
    try:
        with open(active_props_path, "w", encoding="utf-8") as f:
            json.dump(props_data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    # 5-1. Windows Symlink 회피 및 Remotion 서빙을 위해 활성 프로젝트 에셋만 my-video/public/outputs/<folder_name>으로 슬림 동기화
    print("PROGRESS:0.06|Remotion 에셋 동기화 중...", flush=True)
    public_outputs_root = os.path.join(REMOTION_DIR, "public", "outputs")
    os.makedirs(public_outputs_root, exist_ok=True)
    for item in os.listdir(public_outputs_root):
        if item != folder_name and item != ".gitkeep":
            item_path = os.path.join(public_outputs_root, item)
            try:
                if os.path.isdir(item_path):
                    shutil.rmtree(item_path, ignore_errors=True)
                else:
                    os.remove(item_path)
            except Exception:
                pass

    public_target_dir = os.path.join(public_outputs_root, folder_name)
    os.makedirs(public_target_dir, exist_ok=True)
    for root, dirs, files in os.walk(folder_path):
        rel = os.path.relpath(root, folder_path)
        if rel.startswith("remotion_") or "node_modules" in rel or rel.startswith("capcut"):
            continue
        target_sub = os.path.join(public_target_dir, rel) if rel != "." else public_target_dir
        os.makedirs(target_sub, exist_ok=True)
        for f in files:
            if f.endswith(".zip") or f.endswith(".tmp") or "transcode_temp" in f or f == "output.mp4":
                continue
            src_file = os.path.join(root, f)
            dst_file = os.path.join(target_sub, f)
            if not os.path.exists(dst_file) or os.path.getmtime(src_file) > os.path.getmtime(dst_file):
                try:
                    shutil.copy2(src_file, dst_file)
                except OSError as e:
                    print(f"[!] 에셋 복사 실패: {src_file} -> {dst_file}: {e}", flush=True)

    public_assets_dir = os.path.join(public_target_dir, "assets")
    os.makedirs(public_assets_dir, exist_ok=True)
    for cut in cut_videos_info:
        image_name = cut.get("imageFileName")
        if not image_name:
            continue
        source_image = os.path.join(folder_path, "assets", image_name)
        public_image = os.path.join(public_assets_dir, image_name)
        try:
            shutil.copy2(source_image, public_image)
        except OSError as e:
            print(f"[!] 컷 이미지 복사 실패: {source_image} -> {public_image}: {e}", flush=True)
            if os.path.exists(temp_props_path):
                os.remove(temp_props_path)
            return 1

    missing_cut_images = [
        cut["imageFileName"]
        for cut in cut_videos_info
        if cut.get("imageFileName")
        and not os.path.isfile(os.path.join(public_target_dir, "assets", cut["imageFileName"]))
    ]
    if missing_cut_images:
        print(f"[!] Remotion 공개 폴더에 컷 이미지가 없습니다: {', '.join(missing_cut_images)}", flush=True)
        if os.path.exists(temp_props_path):
            os.remove(temp_props_path)
        return 1

    # 5. 리모션 렌더링 명령 실행
    output_video_path = os.path.join(folder_path, "output.mp4")
    
    # composition id는 Root.tsx에 등록된 DynamicVideo 사용
    composition_id = "DynamicVideo"
    
    # 렌더링 도중 폰트나 Rspack 관련 경고 등으로 터미널이 혼잡할 수 있으므로, standard CLI 실행
    # npx remotion render DynamicVideo <output_path> --props=<props_path>
    npx_bin = "npx.cmd" if sys.platform == "win32" else "npx"
    cmd = [
        npx_bin, "remotion", "render",
        composition_id,
        output_video_path,
        f"--props={temp_props_path}",
        "--yes"
    ]

    print(f"[*] Remotion 렌더링 실행 중 (출력 경로: {output_video_path})...", flush=True)
    print(f"[*] 명령어: {' '.join(cmd)}", flush=True)
    print("PROGRESS:0.08|React 컴포지션 빌드 및 렌더러 준비 중...", flush=True)
    
    render_succeeded = False
    encoding_completed = False
    try:
        # my-video 디렉토리에서 명령어 실행 및 실시간 출력 스트리밍
        process = subprocess.Popen(
            cmd,
            cwd=REMOTION_DIR,
            shell=(sys.platform == "win32"),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            encoding="utf-8",
            errors="replace"
        )

        buffer = ""
        while True:
            char = process.stdout.read(1)
            if not char:
                if buffer:
                    line = buffer.strip()
                    if line:
                        print(line, flush=True)
                        encoded_match = re.search(r'\bEncoded\s+(\d+)\s*/\s*(\d+)\b', line, re.IGNORECASE)
                        if encoded_match and encoded_match.group(1) == encoded_match.group(2):
                            encoding_completed = True
                break
            if char in ("\r", "\n"):
                line = buffer.strip()
                buffer = ""
                if not line:
                    continue
                print(line, flush=True)

                encoded_match = re.search(r'\bEncoded\s+(\d+)\s*/\s*(\d+)\b', line, re.IGNORECASE)
                if encoded_match and encoded_match.group(1) == encoded_match.group(2):
                    encoding_completed = True

                # 1. 번들링 진행률 (Bundling 24%)
                m_bundle = re.search(r'Bundling\s+(\d+)%', line, re.IGNORECASE)
                if m_bundle:
                    bpct = int(m_bundle.group(1))
                    prog = 0.08 + (bpct / 100.0) * 0.14
                    print(f"PROGRESS:{prog:.2f}|React 컴포지션 번들링 중 ({bpct}%)...", flush=True)
                    continue

                # 2. 퍼블릭 디렉토리 복사
                if "copying public dir" in line.lower():
                    print("PROGRESS:0.23|에셋 디렉토리 로드 중...", flush=True)
                    continue

                # 3. 프레임 렌더링 (Rendered 150/600 frames 또는 150/600)
                m_frame = re.search(r'(?:Rendered\s+)?(\d+)\s*/\s*(\d+)\s*(?:frames)?', line, re.IGNORECASE)
                if m_frame:
                    try:
                        cur_f = int(m_frame.group(1))
                        tot_f = int(m_frame.group(2))
                        if tot_f > 0 and cur_f <= tot_f:
                            frac = cur_f / tot_f
                            prog = 0.25 + frac * 0.65
                            print(f"PROGRESS:{prog:.2f}|프레임 렌더링 중: {cur_f}/{tot_f} ({int(frac * 100)}%)", flush=True)
                            continue
                    except Exception:
                        pass

                # 4. 최종 인코딩 / muxing
                if any(k in line.lower() for k in ("encoding", "stitch", "mux")):
                    print("PROGRESS:0.92|비디오 및 오디오 최종 인코딩/결합 중...", flush=True)
                    continue
            else:
                buffer += char

        returncode = process.wait()
        output_valid, validation_error = validate_render_output(output_video_path)
        render_succeeded = output_valid and (
            returncode == 0 or encoding_completed
        )

        if render_succeeded:
            if returncode != 0:
                print(
                    f"[!] Remotion 프로세스가 인코딩 완료 후 비정상 종료했습니다 "
                    f"(반환 코드: {returncode}). MP4 검증을 통과해 결과물은 정상 완료로 처리합니다.",
                    flush=True,
                )
            print("PROGRESS:1.00|렌더링 완료!", flush=True)
            print(f"[+] 성공: 비디오가 성공적으로 생성되었습니다 -> {output_video_path}", flush=True)

            # MP4 비디오 완성 후 디스크 공간 절약을 위해 images/ 원본 아카이브 파일 자동 정리
            try:
                images_dir = os.path.join(folder_path, "images")
                if os.path.exists(images_dir):
                    cleaned_bytes = 0
                    for f in list(os.listdir(images_dir)):
                        fp = os.path.join(images_dir, f)
                        if os.path.isfile(fp):
                            cleaned_bytes += os.path.getsize(fp)
                            os.remove(fp)
                    if cleaned_bytes > 0:
                        mb = cleaned_bytes / (1024 * 1024)
                        print(f"[*] MP4 비디오 완성에 따라 images/ 원본 파일 자동 정리 완료 ({mb:.1f} MB 공간 확보)", flush=True)
            except Exception as e:
                print(f"[!] images/ 원본 정리 생략: {e}", flush=True)
        else:
            if returncode != 0:
                print(f"[!] 에러: Remotion 렌더링 명령이 실패했습니다 (반환 코드: {returncode})", flush=True)
            print(f"[!] MP4 검증 실패: {validation_error}", flush=True)
    except subprocess.CalledProcessError as e:
        print(f"[!] 에러: Remotion 렌더링 명령이 실패했습니다 (반환 코드: {e.returncode})", flush=True)
    except Exception as e:
        print(f"[!] 에러: 렌더링 중 오류 발생 - {e}", flush=True)
    finally:
        # 임시 props 파일 제거
        if os.path.exists(temp_props_path):
            os.remove(temp_props_path)
            print("[*] 임시 설정 파일을 삭제했습니다.", flush=True)

    return 0 if render_succeeded else 1

if __name__ == "__main__":
    sys.exit(main())
