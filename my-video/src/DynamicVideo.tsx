import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  Video,
  Img,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { z } from "zod";
import { loadFont } from "@remotion/google-fonts/NotoSansKR";

// Load Noto Sans KR font for Korean subtitles
const { fontFamily } = loadFont("normal", {
  weights: ["700", "900"],
  ignoreTooManyRequestsWarning: true,
});

// Define schema for parameterized rendering
export const dynamicVideoSchema = z.object({
  folderName: z.string(),
  videoFileName: z.string().optional(),
  audioFileName: z.string().optional(),
  disableAudio: z.boolean().optional(),
  thumbnailTitle: z.string().optional(),
  thumbnailDurationFrames: z.number().optional(),
  cutVideos: z
    .array(
      z.object({
        cutIndex: z.number(),
        hasVideo: z.boolean(),
        fileName: z.string().optional().nullable(),
        imageFileName: z.string().optional().nullable(),
      })
    )
    .optional(),
  sceneData: z.array(
    z.object({
      scene_id: z.number(),
      start: z.number(),
      end: z.number(),
      duration_frames: z.number(),
      has_video: z.boolean().optional(),
      text_blocks: z.array(
        z.object({
          text: z.string(),
          start: z.number(),
          end: z.number(),
        })
      ),
    })
  ),
  durationInFrames: z.number(),
});

type DynamicVideoProps = z.infer<typeof dynamicVideoSchema>;

// Thumbnail Hook Overlay (영상 시작 첫 프레임부터 화면 상단에 볼드한 썸네일 타이틀 카드를 노출하여 모바일 쇼츠 피드 썸네일 보장)
const ThumbnailHookOverlay: React.FC<{
  thumbnailTitle: string;
  durationFrames?: number;
}> = ({ thumbnailTitle, durationFrames = 40 }) => {
  const frame = useCurrentFrame();

  if (frame >= durationFrames) {
    return null;
  }

  // 마지막 8프레임 동안 부드러운 페이드아웃
  const fadeFrames = 8;
  const opacity =
    frame > durationFrames - fadeFrames
      ? (durationFrames - frame) / fadeFrames
      : 1;

  return (
    <div
      style={{
        position: "absolute",
        top: "18%",
        left: "50%",
        transform: "translate(-50%, -50%)",
        width: "90%",
        textAlign: "center",
        zIndex: 25,
        pointerEvents: "none",
        opacity,
      }}
    >
      <div
        style={{
          fontFamily,
          fontSize: "64px",
          fontWeight: 900,
          color: "#FF2A85",
          textShadow: `
            -5px -5px 0 #000,  
             5px -5px 0 #000,
            -5px  5px 0 #000,
             5px  5px 0 #000,
             0px 6px 18px rgba(0, 0, 0, 0.95)
          `,
          display: "inline-block",
          lineHeight: 1.25,
          wordBreak: "keep-all",
          letterSpacing: "-1.5px",
        }}
      >
        {thumbnailTitle}
      </div>
    </div>
  );
};

// Subtitle Overlay component (부드러운 자막 씬 전환 애니메이션)
const SubtitleOverlay: React.FC<{
  sceneData: DynamicVideoProps["sceneData"];
}> = ({ sceneData }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentTime = frame / fps;

  // Flatten all text blocks across all scenes to check against global time
  const allBlocks = sceneData.flatMap((scene) => scene.text_blocks);

  // Find the active text block for the current timestamp
  const currentBlock = allBlocks.find(
    (block) => currentTime >= block.start && currentTime <= block.end
  );

  if (!currentBlock) {
    return null;
  }

  // 자막 씬 전환 시 깜빡임/튐 방지: 4프레임 부드러운 페이드인/아웃 & 마이크로 스케일 팝
  const blockStartFrame = Math.round(currentBlock.start * fps);
  const blockEndFrame = Math.round(currentBlock.end * fps);
  const localFrame = frame - blockStartFrame;
  const remainingFrame = blockEndFrame - frame;
  const fadeFrames = 4;

  const inProgress = Math.min(1, Math.max(0, localFrame / fadeFrames));
  const inOpacity = (1 - Math.cos(inProgress * Math.PI)) / 2;

  const outProgress = Math.min(1, Math.max(0, remainingFrame / fadeFrames));
  const outOpacity = (1 - Math.cos(outProgress * Math.PI)) / 2;

  const opacity = Math.min(inOpacity, outOpacity);
  const scale = 0.96 + 0.04 * inOpacity;

  return (
    <div
      style={{
        position: "absolute",
        top: "65.7%",
        left: "50%",
        transform: `translate(-50%, -50%) scale(${scale})`,
        width: "90%",
        textAlign: "center",
        zIndex: 50,
        pointerEvents: "none",
        opacity,
      }}
    >
      <div
        style={{
          fontFamily,
          fontSize: "63px",
          fontWeight: 900,
          color: "#FFFFFF",
          textShadow: `
            -4px -4px 0 #000,  
             4px -4px 0 #000,
            -4px  4px 0 #000,
             4px  4px 0 #000,
             0px  5px 12px rgba(0, 0, 0, 0.9)
          `,
          backgroundColor: "rgba(0, 0, 0, 0.45)",
          padding: "16px 28px",
          borderRadius: "20px",
          display: "inline-block",
          lineHeight: 1.3,
          wordBreak: "keep-all",
          letterSpacing: "-1px",
        }}
      >
        {currentBlock.text}
      </div>
    </div>
  );
};

// Smooth Cut Media Component with Film Dissolve (Soft Blur + Cosine Easing Crossfade) & Ken Burns Camera Motion
const SmoothCutMedia: React.FC<{
  videoSrc?: string | null;
  imageSrc: string;
  hasVideo: boolean;
  cutDuration: number;
  sequenceDuration: number;
  isFirstCut: boolean;
  isLastCut: boolean;
  cutIndex: number;
  transitionFrames: number;
}> = ({
  videoSrc,
  imageSrc,
  hasVideo,
  cutDuration,
  sequenceDuration,
  isFirstCut,
  isLastCut,
  cutIndex,
  transitionFrames,
}) => {
  const frame = useCurrentFrame();

  // 1. 진입(In) 트랜지션: 첫 컷이 아닐 때 0 -> 1 페이드인 & 6px -> 0px 포커스
  let inProgress = 1;
  if (!isFirstCut) {
    const rawIn = Math.min(1, Math.max(0, frame / transitionFrames));
    inProgress = (1 - Math.cos(rawIn * Math.PI)) / 2; // Cosine S-curve easing
  }

  // 2. 퇴장(Out) 트랜지션: 마지막 컷이 아닐 때 cutDuration ~ sequenceDuration 구간 동안 1 -> 0 페이드아웃 & 0px -> 6px 블러
  let outProgress = 1;
  if (!isLastCut && frame >= cutDuration) {
    const outFramesElapsed = frame - cutDuration;
    const rawOut = Math.min(1, Math.max(0, 1 - outFramesElapsed / transitionFrames));
    outProgress = (1 - Math.cos(rawOut * Math.PI)) / 2;
  }

  const opacity = Math.min(inProgress, outProgress);

  // 블러 디졸브: 전환 중일 때 부드럽게 최대 6px 소프트 블러 적용 (자연스러운 안개 효과)
  const inBlur = (1 - inProgress) * 6;
  const outBlur = (1 - outProgress) * 6;
  const blurAmount = Math.max(inBlur, outBlur);

  // 3. 켄 번스(Ken Burns) 강력한 다이내믹 카메라 모션 (강한 줌인/줌아웃 & 슬로우 무빙)
  // 홀수 컷: 1.02 -> 1.34 (강력하고 확실한 줌인, 약 32% 확대)
  // 짝수 컷: 1.34 -> 1.02 (시원하게 빠지는 강력한 줌아웃)
  const isZoomIn = cutIndex % 2 !== 0;
  const motionProgress = Math.min(1, Math.max(0, frame / Math.max(1, sequenceDuration)));
  const smoothMotion = (1 - Math.cos(motionProgress * Math.PI)) / 2;

  const scale = hasVideo
    ? 1.0
    : isZoomIn
    ? 1.02 + smoothMotion * 0.32 // 1.02 -> 1.34 (강력한 줌인)
    : 1.34 - smoothMotion * 0.32; // 1.34 -> 1.02 (강력한 줌아웃)

  const translateY = hasVideo
    ? 0
    : cutIndex % 3 === 0
    ? -40 + smoothMotion * 80
    : cutIndex % 3 === 1
    ? 40 - smoothMotion * 80
    : 0;

  const translateX = hasVideo
    ? 0
    : cutIndex % 2 === 0
    ? -25 + smoothMotion * 50
    : 25 - smoothMotion * 50;

  return (
    <div
      style={{
        width: "100%",
        height: "100%",
        position: "relative",
        background: "transparent",
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        overflow: "hidden",
        opacity,
        filter: blurAmount > 0.1 ? `blur(${blurAmount.toFixed(1)}px)` : "none",
      }}
    >
      <div
        style={{
          width: "100%",
          height: "100%",
          transform: `scale(${scale}) translate(${translateX}px, ${translateY}px)`,
          transformOrigin: "center 45%",
          display: "flex",
          justifyContent: "center",
          alignItems: "center",
        }}
      >
        {hasVideo && videoSrc ? (
          <Video
            src={videoSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
            }}
            muted
            loop
          />
        ) : (
          <Img
            src={imageSrc}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
            }}
            onError={(e) => {
              (e.target as HTMLElement).style.display = "none";
            }}
          />
        )}
      </div>
    </div>
  );
};

export const DynamicVideo: React.FC<DynamicVideoProps> = ({
  folderName,
  videoFileName,
  audioFileName,
  disableAudio,
  thumbnailTitle,
  thumbnailDurationFrames,
  cutVideos,
  sceneData,
  durationInFrames,
}) => {
  const actualAudioFile = audioFileName || "output_1.2x.wav";
  const audioSrc = staticFile(`outputs/${folderName}/${actualAudioFile}`);
  const singleVideoSrc = videoFileName
    ? staticFile(`outputs/${folderName}/${videoFileName}`)
    : null;

  // 6컷 시퀀스 모드 판단:
  // 1) cutVideos가 전달되었거나,
  // 2) 단일 비디오가 없고 씬별 mp4도 없는 경우 기본 6컷 이미지 시퀀스 자동 적용
  const hasSceneVideos = sceneData && sceneData.some((s) => s.has_video);
  const useCutSequence =
    (cutVideos && cutVideos.length > 0) || (!singleVideoSrc && !hasSceneVideos);

  const cutsToRender =
    cutVideos && cutVideos.length > 0
      ? cutVideos
      : [1, 2, 3, 4, 5, 6].map((idx) => ({
          cutIndex: idx,
          hasVideo: false,
          fileName: null,
        }));

  const transitionFrames = 22; // 약 0.73초 고급 필름 디졸브 (부드러운 크로스페이드 + 블러 포커스)

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000" }}>
      {/* 1. Background Video Layer */}
      {useCutSequence ? (
        // 6컷 AI 비디오/이미지 시퀀스 모드 (부드러운 크로스페이드 오버랩 + 켄 번스 무빙)
        cutsToRender.map((cut, idx) => {
          const totalCuts = cutsToRender.length;
          const startFrame = Math.round((idx * durationInFrames) / totalCuts);
          const endFrame = Math.round(((idx + 1) * durationInFrames) / totalCuts);
          const cutDuration = Math.max(1, endFrame - startFrame);
          const isLastCut = idx === totalCuts - 1;

          // 이전 컷이 다음 컷이 페이드인되는 동안 아래에서 받쳐주도록 sequenceDuration을 오버랩 확장
          const sequenceDuration = isLastCut
            ? cutDuration
            : Math.min(
                cutDuration + transitionFrames,
                durationInFrames - startFrame
              );

          const videoSrc = cut.fileName
            ? staticFile(`outputs/${folderName}/${cut.fileName}`)
            : staticFile(`outputs/${folderName}/cut${cut.cutIndex}.mp4`);
          const imageFileName = cut.imageFileName || `cut${cut.cutIndex}_9_16.jpg`;
          const imageSrc = staticFile(
            `outputs/${folderName}/assets/${imageFileName}`
          );

          return (
            <Sequence
              key={`cut_${cut.cutIndex}_${idx}`}
              from={startFrame}
              durationInFrames={sequenceDuration}
              style={{ zIndex: idx + 1 }}
            >
              <SmoothCutMedia
                videoSrc={cut.hasVideo ? videoSrc : null}
                imageSrc={imageSrc}
                hasVideo={cut.hasVideo}
                cutDuration={cutDuration}
                sequenceDuration={sequenceDuration}
                isFirstCut={idx === 0}
                isLastCut={isLastCut}
                cutIndex={cut.cutIndex}
                transitionFrames={transitionFrames}
              />
            </Sequence>
          );
        })
      ) : singleVideoSrc ? (
        // 단일 비디오 모드 (예: video.mov / video.mp4)
        <Video
          src={singleVideoSrc}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
          }}
          muted={!disableAudio}
        />
      ) : (
        // 씬별 분할 비디오 모드 (크로스페이드 및 켄 번스 적용)
        sceneData.map((scene, index) => {
          const startFrame =
            index === 0 ? 0 : Math.round(sceneData[index - 1].end * 30);
          const endFrame = Math.round(scene.end * 30);
          const cutDuration = Math.max(1, endFrame - startFrame);
          const isLastScene = index === sceneData.length - 1;
          const sequenceDuration = isLastScene
            ? cutDuration
            : Math.min(
                cutDuration + transitionFrames,
                durationInFrames - startFrame
              );

          const cutIndex = ((scene.scene_id - 1) % 6) + 1;
          const matchingCut = cutVideos?.find((c) => c.cutIndex === cutIndex);
          const imageFileName =
            matchingCut?.imageFileName || `cut${cutIndex}_9_16.jpg`;
          const videoSrc = staticFile(
            `outputs/${folderName}/scene${scene.scene_id}.mp4`
          );
          const imageSrc = staticFile(
            `outputs/${folderName}/assets/${imageFileName}`
          );

          return (
            <Sequence
              key={`scene_${scene.scene_id}`}
              from={startFrame}
              durationInFrames={sequenceDuration}
              style={{ zIndex: index + 1 }}
            >
              <SmoothCutMedia
                videoSrc={scene.has_video ? videoSrc : null}
                imageSrc={imageSrc}
                hasVideo={scene.has_video || false}
                cutDuration={cutDuration}
                sequenceDuration={sequenceDuration}
                isFirstCut={index === 0}
                isLastCut={isLastScene}
                cutIndex={cutIndex}
                transitionFrames={transitionFrames}
              />
            </Sequence>
          );
        })
      )}

      {/* 2. Combined Background Audio Track (나레이션) */}
      {!disableAudio && folderName && <Audio src={audioSrc} />}

      {/* 3. Global Subtitles Overlay */}
      <SubtitleOverlay sceneData={sceneData} />

      {/* 4. Thumbnail Hook Headline Overlay (영상 프레임 0부터 첫 1.3초간 노출되어 모바일 쇼츠 썸네일로 자동 인식) */}
      {thumbnailTitle && (
        <ThumbnailHookOverlay
          thumbnailTitle={thumbnailTitle}
          durationFrames={thumbnailDurationFrames || 40}
        />
      )}
    </AbsoluteFill>
  );
};
