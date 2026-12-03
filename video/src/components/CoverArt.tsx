import React from 'react';
import {AbsoluteFill} from 'remotion';
import {MacDock, MacMenuBar, MacWallpaper, MacWindow} from './MacChrome';
import {
  BrowserPrWindowContent,
  EditorFinderWindowContent,
  GeminiAppWindowContent,
  TerminalWindowContent,
} from './DesktopWindows';
import {MacCursorLayer} from './CameraRig';
import {DESKTOP_THEME, FONT_MONO, FONT_SANS, STAGE_HEIGHT, STAGE_WIDTH} from '../theme';

export type CoverRatio = '16:9' | '9:16' | '3:4';

export type CoverArtProps = {
  ratio?: CoverRatio;
};

/**
 * 16:9 Landscape Desktop Snapshot (1920x1080):
 * Non-overlapping Terminal badge + exact staticPos on "Merge pull request" button.
 */
const LandscapeDesktopCapture: React.FC<{cameraScale: number}> = ({cameraScale}) => {
  return (
    <div
      style={{
        position: 'relative',
        width: STAGE_WIDTH,
        height: STAGE_HEIGHT,
        overflow: 'hidden',
      }}
    >
      <MacWallpaper frame={1140} />
      <MacMenuBar
        activeApp="safari"
        watchStatusText="gemwatch · notified fix-42"
        watchHighlight
      />

      {/* Top-Left: Terminal gemwatch (right edge 48 + 712 = 760 < Gemini x=768, zero badge overlap!) */}
      <MacWindow
        x={48}
        y={68}
        width={712}
        height={396}
        title="Terminal"
        subtitle="— gemwatch 3.0s loop"
        active={false}
        zIndex={18}
      >
        <TerminalWindowContent frame={805} fps={30} activeTab="gemwatch" />
      </MacWindow>

      {/* Top-Right: Gemini Desktop App */}
      <MacWindow
        x={768}
        y={58}
        width={1096}
        height={492}
        title="Gemini"
        subtitle="— Carbon Task Mode"
        active={false}
        zIndex={20}
      >
        <GeminiAppWindowContent frame={600} />
      </MacWindow>

      {/* Bottom-Left: Finder / Editor .gemini-tasks/fix-42.status.json */}
      <MacWindow
        x={92}
        y={494}
        width={836}
        height={436}
        title="payment-api — fix-42.status.json"
        subtitle=".gemini-tasks/"
        active={false}
        zIndex={24}
      >
        <EditorFinderWindowContent frame={576} />
      </MacWindow>

      {/* Foreground Right: GitHub PR #128 Green Checks */}
      <MacWindow
        x={836}
        y={416}
        width={968}
        height={514}
        title="Pull Request #128 · 37chengshan/payment-api"
        active
        zIndex={34}
      >
        <BrowserPrWindowContent frame={1145} checksGreenFrame={1108} />
      </MacWindow>

      <MacDock activeApp="safari" orcaRunning safariRunning />

      {/* Chromium-verified center of green "Merge pull request" button: (1705, 694) */}
      <MacCursorLayer
        frame={1140}
        fps={30}
        cameraScale={cameraScale}
        staticPos={{x: 1705, y: 694, rippleProgress: 0.45}}
      />
    </div>
  );
};

/**
 * Dedicated Vertical (9:16) & 3:4 Desktop Window Cascade:
 * Fits 100% horizontally within 1080px canvas (x: 54..1026) with zero horizontal text clipping,
 * and places the cursor + click ripple right onto the green "Merge pull request" button.
 */
const PortraitDesktopStack: React.FC<{is3x4: boolean}> = ({is3x4}) => {
  const topStart = is3x4 ? 196 : 336;
  const cardWidth = 972;
  const leftX = 54;
  const prTop = topStart + (is3x4 ? 632 : 736);

  return (
    <div style={{position: 'absolute', inset: 0, pointerEvents: 'none'}}>
      {/* Top Window: Terminal gemwatch */}
      <MacWindow
        x={leftX}
        y={topStart}
        width={cardWidth}
        height={is3x4 ? 326 : 376}
        title="Terminal"
        subtitle="— gemtask & gemwatch (3.0s loop)"
        active={false}
        zIndex={18}
      >
        <TerminalWindowContent frame={805} fps={30} activeTab="gemwatch" />
      </MacWindow>

      {/* Middle Window: .gemini-tasks/fix-42.status.json ("state": "done") */}
      <MacWindow
        x={leftX + 18}
        y={topStart + (is3x4 ? 290 : 344)}
        width={cardWidth - 18}
        height={is3x4 ? 376 : 424}
        title="payment-api — fix-42.status.json"
        subtitle=".gemini-tasks/"
        active={false}
        zIndex={24}
      >
        <EditorFinderWindowContent frame={576} />
      </MacWindow>

      {/* Foreground Bottom Window: GitHub Pull Request #128 */}
      <MacWindow
        x={leftX}
        y={prTop}
        width={cardWidth}
        height={is3x4 ? 484 : 500}
        title="Pull Request #128 · 37chengshan/payment-api"
        active
        zIndex={34}
      >
        <BrowserPrWindowContent frame={1145} checksGreenFrame={1108} />
      </MacWindow>

      {/* Exact DOM center of "Merge pull request" button inside 972px-wide Browser window: (+869, +278) */}
      <MacCursorLayer
        frame={1140}
        fps={30}
        cameraScale={1.08}
        staticPos={{
          x: leftX + cardWidth - 103,
          y: prTop + 278,
          rippleProgress: 0.45,
        }}
      />
    </div>
  );
};

export const CoverArt: React.FC<CoverArtProps> = ({ratio = '16:9'}) => {
  const isLandscape = ratio === '16:9';
  const isVertical = ratio === '9:16';

  return (
    <AbsoluteFill
      style={{
        backgroundColor: DESKTOP_THEME.wallpaperBase,
        fontFamily: FONT_SANS,
        color: DESKTOP_THEME.inkPrimary,
        overflow: 'hidden',
      }}
    >
      <MacWallpaper frame={1140} />

      {isLandscape ? (
        <div
          style={{
            position: 'absolute',
            left: 96,
            top: 86,
            width: STAGE_WIDTH,
            height: STAGE_HEIGHT,
            transformOrigin: '0 0',
            transform: 'scale(0.90)',
            borderRadius: 18,
            overflow: 'hidden',
            boxShadow:
              '0 0 0 1px rgba(15, 23, 42, 0.09), 0 30px 80px -16px rgba(15, 23, 42, 0.22)',
          }}
        >
          <LandscapeDesktopCapture cameraScale={0.9} />
        </div>
      ) : (
        <PortraitDesktopStack is3x4={!isVertical} />
      )}

      {/* Minimal Clean Small Title Header */}
      <div
        style={{
          position: 'absolute',
          top: isVertical ? 216 : isLandscape ? 24 : 78,
          left: isLandscape ? 98 : 54,
          right: isLandscape ? 98 : 54,
          display: 'flex',
          flexDirection: isLandscape ? 'row' : 'column',
          alignItems: isLandscape ? 'center' : 'flex-start',
          justifyContent: 'space-between',
          gap: isLandscape ? 20 : 10,
          zIndex: 50,
        }}
      >
        <div style={{display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap'}}>
          <span
            style={{
              padding: '4px 11px',
              borderRadius: 999,
              backgroundColor: 'rgba(255, 255, 255, 0.88)',
              boxShadow: '0 1px 4px rgba(15,23,42,0.06), 0 0 0 1px rgba(15,23,42,0.08)',
              fontFamily: FONT_MONO,
              fontSize: isLandscape ? 14 : 16,
              fontWeight: 700,
              color: '#2563EB',
            }}
          >
            gemini-carbon-kit
          </span>
          <span
            style={{
              fontSize: isLandscape ? 22 : isVertical ? 28 : 26,
              fontWeight: 650,
              letterSpacing: '-0.015em',
              color: DESKTOP_THEME.inkPrimary,
            }}
          >
            把桌面版 Gemini App 变成自动交 PR 的本地 Agent
          </span>
        </div>

        <div
          style={{
            fontFamily: FONT_MONO,
            fontSize: isLandscape ? 13.5 : 15,
            fontWeight: 550,
            color: DESKTOP_THEME.inkSecondary,
          }}
        >
          gemtask · status.json · gemwatch · Orca Webhook
        </div>
      </div>

      {isVertical && (
        <div
          style={{
            position: 'absolute',
            bottom: 242,
            left: 54,
            right: 54,
            display: 'flex',
            justifyContent: 'center',
            zIndex: 50,
          }}
        >
          <div
            style={{
              padding: '7px 16px',
              borderRadius: 999,
              backgroundColor: 'rgba(255, 255, 255, 0.88)',
              boxShadow: '0 4px 14px rgba(15,23,42,0.10), 0 0 0 1px rgba(15,23,42,0.08)',
              fontFamily: FONT_MONO,
              fontSize: 15.5,
              fontWeight: 600,
              color: DESKTOP_THEME.inkSecondary,
            }}
          >
            github.com/37chengshan/gemini-carbon-kit · MIT
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
