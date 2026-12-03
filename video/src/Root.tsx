import React from 'react';
import {Composition, Still} from 'remotion';
import {GeminiCarbonVideo} from './Video';
import {CoverArt} from './components/CoverArt';

export const VIDEO_FPS = 30;
// 45 seconds @ 30fps = 1350 frames (6 Screen Studio desktop beats + clean GitHub URL outro)
export const VIDEO_DURATION_FRAMES = 1350;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* 16:9 Landscape Simulated macOS Screen-Recording Demo (1920x1080) */}
      <Composition
        id="GeminiCarbonLandscape"
        component={GeminiCarbonVideo}
        durationInFrames={VIDEO_DURATION_FRAMES}
        fps={VIDEO_FPS}
        width={1920}
        height={1080}
        defaultProps={{orientation: 'landscape' as const}}
      />

      {/* 9:16 Vertical Cropped-Focus macOS Demo (1080x1920, dedicated camera track) */}
      <Composition
        id="GeminiCarbonVertical"
        component={GeminiCarbonVideo}
        durationInFrames={VIDEO_DURATION_FRAMES}
        fps={VIDEO_FPS}
        width={1080}
        height={1920}
        defaultProps={{orientation: 'vertical' as const}}
      />

      {/* Light macOS Desktop Capture Covers in 3 Aspect Ratios */}
      <Still
        id="Cover16x9"
        component={CoverArt}
        width={1920}
        height={1080}
        defaultProps={{ratio: '16:9' as const}}
      />
      <Still
        id="Cover9x16"
        component={CoverArt}
        width={1080}
        height={1920}
        defaultProps={{ratio: '9:16' as const}}
      />
      <Still
        id="Cover3x4"
        component={CoverArt}
        width={1080}
        height={1440}
        defaultProps={{ratio: '3:4' as const}}
      />
    </>
  );
};
