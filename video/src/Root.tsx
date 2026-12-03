import React from 'react';
import {Composition, Still} from 'remotion';
import {GeminiCarbonVideo} from './Video';
import {CoverArt} from './components/CoverArt';

export const VIDEO_FPS = 30;
// 48 seconds @ 30fps = 1440 frames (13 rapid visual beats every 3-4 seconds)
export const VIDEO_DURATION_FRAMES = 1440;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* 16:9 Landscape Video for Bilibili / YouTube / X (Title >=88px, Body >=40px) */}
      <Composition
        id="GeminiCarbonLandscape"
        component={GeminiCarbonVideo}
        durationInFrames={VIDEO_DURATION_FRAMES}
        fps={VIDEO_FPS}
        width={1920}
        height={1080}
        defaultProps={{orientation: 'landscape' as const}}
      />

      {/* 9:16 Vertical Video for Douyin / Shorts / Xiaohongshu (Dedicated Layout, Body >=48px) */}
      <Composition
        id="GeminiCarbonVertical"
        component={GeminiCarbonVideo}
        durationInFrames={VIDEO_DURATION_FRAMES}
        fps={VIDEO_FPS}
        width={1080}
        height={1920}
        defaultProps={{orientation: 'vertical' as const}}
      />

      {/* Light-Mode Launch Cover Stills in 3 Dedicated Aspect Ratios */}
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
