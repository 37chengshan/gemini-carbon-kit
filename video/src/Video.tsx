import React from 'react';
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from 'remotion';
import {DesktopStage} from './scenes/DesktopStage';
import {OutroOverlay} from './scenes/OutroOverlay';
import {evaluateCameraRig} from './components/CameraRig';
import {MacWallpaper} from './components/MacChrome';
import {Subtitles} from './components/Subtitles';
import {
  DESKTOP_THEME,
  FONT_SANS,
  STAGE_HEIGHT,
  STAGE_WIDTH,
  VideoOrientation,
} from './theme';

export type {VideoOrientation};

export type GeminiCarbonVideoProps = {
  orientation?: VideoOrientation;
};

export const GeminiCarbonVideo: React.FC<GeminiCarbonVideoProps> = ({
  orientation = 'landscape',
}) => {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();

  const cam = evaluateCameraRig(orientation, frame, fps, width, height);

  return (
    <AbsoluteFill
      style={{
        backgroundColor: DESKTOP_THEME.wallpaperBase,
        fontFamily: FONT_SANS,
        color: DESKTOP_THEME.inkPrimary,
        overflow: 'hidden',
      }}
    >
      {/* Full-bleed Studio Light Wallpaper behind camera stage (prevents any seam on 9:16 pans) */}
      <MacWallpaper frame={frame} />

      {/* Camera-Tracked 1920x1080 Simulated macOS Desktop Stage */}
      <div
        style={{
          width: STAGE_WIDTH,
          height: STAGE_HEIGHT,
          transformOrigin: '0 0',
          transform: `translate3d(${cam.tx.toFixed(2)}px, ${cam.ty.toFixed(2)}px, 0) scale(${cam.scale.toFixed(4)})`,
          filter:
            cam.motionBlurPx > 0.25
              ? `blur(${(cam.motionBlurPx * 0.42).toFixed(2)}px)`
              : 'none',
          willChange: 'transform',
        }}
      >
        <DesktopStage
          frame={frame}
          fps={fps}
          cameraScale={cam.scale}
          orientation={orientation}
        />
      </div>

      {/* Minimal Small Caption Pill + Subtle Corner Step HUD */}
      <Subtitles orientation={orientation} />

      {/* Minimal End Card: Repo Name + GitHub URL (41.0s - 45.0s) */}
      <OutroOverlay orientation={orientation} startFrame={1230} />
    </AbsoluteFill>
  );
};
