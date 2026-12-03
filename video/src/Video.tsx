import React from 'react';
import {AbsoluteFill, Sequence, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {ConceptScene} from './scenes/ConceptScene';
import {DemoScene} from './scenes/DemoScene';
import {Subtitles} from './components/Subtitles';

export type VideoOrientation = 'landscape' | 'vertical';

export interface GeminiCarbonVideoProps {
  orientation: VideoOrientation;
}

const FONT_STACK =
  '"Inter", "SF Pro Display", "PingFang SC", "Microsoft YaHei", "Segoe UI", system-ui, sans-serif';

export const GeminiCarbonVideo: React.FC<GeminiCarbonVideoProps> = ({orientation}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const isVertical = orientation === 'vertical';
  const progress = interpolate(frame, [0, durationInFrames - 1], [0, 100], {
    extrapolateRight: 'clamp',
  });

  const actLabel =
    frame < 480 ? 'ACT 01 · ARCHITECTURE' : 'ACT 02 · LIVE WORKFLOW';

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#070B14',
        backgroundImage:
          'radial-gradient(circle at 20% 15%, rgba(56, 189, 248, 0.14), transparent 45%), radial-gradient(circle at 82% 80%, rgba(16, 185, 129, 0.12), transparent 45%)',
        color: '#F8FAFC',
        fontFamily: FONT_STACK,
        overflow: 'hidden',
      }}
    >
      {/* Subtle engineering grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(rgba(148, 163, 184, 0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(148, 163, 184, 0.05) 1px, transparent 1px)',
          backgroundSize: isVertical ? '48px 48px' : '64px 64px',
        }}
      />

      {/* Top HUD Bar */}
      <div
        style={{
          position: 'absolute',
          top: isVertical ? 64 : 36,
          left: isVertical ? 48 : 64,
          right: isVertical ? 48 : 64,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          zIndex: 20,
        }}
      >
        <div style={{display: 'flex', alignItems: 'center', gap: 14}}>
          <div
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              backgroundColor: '#38BDF8',
              boxShadow: '0 0 16px #38BDF8',
            }}
          />
          <span
            style={{
              fontSize: isVertical ? 26 : 22,
              fontWeight: 700,
              letterSpacing: 1.2,
              color: '#E2E8F0',
            }}
          >
            gemini-carbon-kit
          </span>
          <span
            style={{
              fontSize: isVertical ? 20 : 16,
              padding: '4px 12px',
              borderRadius: 999,
              backgroundColor: 'rgba(56, 189, 248, 0.14)',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              color: '#7DD3FC',
              fontWeight: 600,
            }}
          >
            MIT OPEN SOURCE
          </span>
        </div>

        <div
          style={{
            fontSize: isVertical ? 20 : 18,
            fontWeight: 600,
            letterSpacing: 1.6,
            color: '#94A3B8',
          }}
        >
          {actLabel}
        </div>
      </div>

      {/* Act I: 0s - 16s (480 frames) — Concept & 4-Node Relationship Graph */}
      <Sequence from={0} durationInFrames={480}>
        <ConceptScene orientation={orientation} />
      </Sequence>

      {/* Act II: 16s - 48s (960 frames) — Dispatch -> status.json -> 3s Wakeup -> Auto PR */}
      <Sequence from={480} durationInFrames={960}>
        <DemoScene orientation={orientation} />
      </Sequence>

      {/* Synchronized Bilingual Subtitles (No Voiceover) */}
      <Subtitles orientation={orientation} />

      {/* Bottom Timeline Progress Bar */}
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          height: 6,
          width: `${progress}%`,
          background: 'linear-gradient(90deg, #38BDF8, #34D399, #A78BFA)',
          zIndex: 30,
        }}
      />
    </AbsoluteFill>
  );
};
