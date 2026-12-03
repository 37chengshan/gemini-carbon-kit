import React from 'react';
import {spring} from 'remotion';
import {
  AppId,
  MacDock,
  MacMenuBar,
  MacNotificationBanner,
  MacWallpaper,
  MacWindow,
} from '../components/MacChrome';
import {
  BrowserPrWindowContent,
  EditorFinderWindowContent,
  GeminiAppWindowContent,
  OrcaWindowContent,
  TerminalWindowContent,
} from '../components/DesktopWindows';
import {MacCursorLayer} from '../components/CameraRig';
import {
  FONT_MONO,
  STAGE_HEIGHT,
  STAGE_WIDTH,
  VideoOrientation,
  safeEnvelope,
  safeInterpolate,
} from '../theme';

export const DesktopStage: React.FC<{
  frame: number;
  fps: number;
  cameraScale: number;
  orientation: VideoOrientation;
}> = ({frame, fps, cameraScale, orientation}) => {
  const isVertical = orientation === 'vertical';

  // Synchronized with exact cursor click frames (214, 442, 660, 885, 1030)
  let activeApp: AppId = 'terminal';
  if (frame >= 1030) {
    activeApp = 'safari';
  } else if (frame >= 885) {
    activeApp = 'orca';
  } else if (frame >= 660) {
    activeApp = 'terminal';
  } else if (frame >= 442) {
    activeApp = 'code';
  } else if (frame >= 214) {
    activeApp = 'gemini';
  }

  const terminalTab: 'gemtask' | 'gemwatch' = frame >= 660 ? 'gemwatch' : 'gemtask';

  const editorIn =
    frame >= 425
      ? spring({
          frame: frame - 425,
          fps,
          config: {mass: 0.9, stiffness: 195, damping: 22},
        })
      : 0;

  const orcaIn =
    frame >= 885
      ? spring({
          frame: frame - 885,
          fps,
          config: {mass: 0.9, stiffness: 195, damping: 22},
        })
      : 0;

  const browserIn =
    frame >= 1030
      ? spring({
          frame: frame - 1030,
          fps,
          config: {mass: 0.92, stiffness: 185, damping: 22},
        })
      : 0;

  const zTerminal = activeApp === 'terminal' ? 36 : 18;
  const zGemini = activeApp === 'gemini' ? 35 : 20;
  const zEditor = activeApp === 'code' ? 37 : 22;
  const zOrca = activeApp === 'orca' ? 38 : 24;
  const zBrowser = activeApp === 'safari' ? 40 : 26;

  const orcaOpacity =
    frame < 885
      ? 0
      : frame >= 1035
        ? safeInterpolate(frame, [1035, 1055], [1, 0.58])
        : safeInterpolate(orcaIn, [0, 0.5], [0, 1]);

  // Return keystroke HUD right on Terminal Enter (frames 146..182)
  const returnHudAlpha =
    frame >= 146 && frame <= 182 ? safeEnvelope(frame, 146, 5, 9, 182) : 0;

  return (
    <div
      style={{
        position: 'relative',
        width: STAGE_WIDTH,
        height: STAGE_HEIGHT,
        overflow: 'hidden',
      }}
    >
      <MacWallpaper frame={frame} />

      <MacMenuBar
        activeApp={activeApp}
        watchStatusText={
          frame >= 784 ? 'gemwatch · notified fix-42' : 'gemwatch · 3.0s loop'
        }
        watchHighlight={frame >= 784}
      />

      {/* 1. Terminal Window (Top-Left Cascade) */}
      <MacWindow
        x={76}
        y={114}
        width={790}
        height={446}
        title="Terminal"
        subtitle="— gemtask & gemwatch"
        active={activeApp === 'terminal'}
        zIndex={zTerminal}
        rightSlot={
          <span style={{fontFamily: FONT_MONO, fontSize: 11, color: '#64748B'}}>zsh · 80×24</span>
        }
      >
        <TerminalWindowContent frame={frame} fps={fps} activeTab={terminalTab} />
      </MacWindow>

      {/* Subtle ↵ Return Keycap HUD parked cleanly in right margin above command line */}
      {returnHudAlpha > 0.01 && (
        <div
          style={{
            position: 'absolute',
            left: 748,
            top: 194,
            zIndex: 65,
            opacity: returnHudAlpha,
            padding: '4px 10px',
            borderRadius: 7,
            backgroundColor: 'rgba(15, 23, 42, 0.82)',
            color: '#F8FAFC',
            fontFamily: FONT_MONO,
            fontSize: 11.5,
            fontWeight: 600,
            boxShadow: '0 6px 16px rgba(15, 23, 42, 0.22)',
          }}
        >
          ↵ Return
        </div>
      )}

      {/* 2. Gemini Desktop App Window (Center-Right Main Stage) */}
      <MacWindow
        x={716}
        y={82}
        width={1112}
        height={536}
        title="Gemini"
        subtitle="— Carbon Task Mode"
        active={activeApp === 'gemini'}
        zIndex={zGemini}
      >
        <GeminiAppWindowContent frame={frame} />
      </MacWindow>

      {/* 3. Finder / Editor Window (width=820 keeps "done" + STATUS: DONE inside single 9:16 frame) */}
      {frame >= 425 && (
        <MacWindow
          x={856}
          y={458}
          width={820}
          height={452}
          title="payment-api — fix-42.status.json"
          subtitle=".gemini-tasks/"
          active={activeApp === 'code'}
          zIndex={zEditor}
          opacity={safeInterpolate(editorIn, [0, 0.45], [0, 1])}
          scale={safeInterpolate(editorIn, [0, 1], [0.95, 1])}
        >
          <EditorFinderWindowContent frame={frame} />
        </MacWindow>
      )}

      {/* 4. Orca Orchestrator Console Window */}
      {frame >= 885 && (
        <MacWindow
          x={590}
          y={292}
          width={760}
          height={356}
          title="Orca Orchestrator"
          subtitle="— Post-Sandbox Pipeline"
          active={activeApp === 'orca'}
          zIndex={zOrca}
          opacity={orcaOpacity}
          scale={safeInterpolate(orcaIn, [0, 1], [0.95, 1])}
        >
          <OrcaWindowContent frame={frame} />
        </MacWindow>
      )}

      {/* 5. Safari / Browser Window (GitHub Pull Request #128) */}
      {frame >= 1030 && (
        <MacWindow
          x={548}
          y={228}
          width={916}
          height={512}
          title="Pull Request #128 · 37chengshan/payment-api"
          active={activeApp === 'safari'}
          zIndex={zBrowser}
          opacity={safeInterpolate(browserIn, [0, 0.45], [0, 1])}
          scale={safeInterpolate(browserIn, [0, 1], [0.95, 1])}
        >
          <BrowserPrWindowContent frame={frame} checksGreenFrame={1108} />
        </MacWindow>
      )}

      {/* 6. Top-Right macOS Notification Banner */}
      <MacNotificationBanner frame={frame} fps={fps} enterFrame={856} exitFrame={965} />

      {/* 7. Bottom Frosted macOS Dock (hidden on 9:16 so bottom caption never overlaps dock) */}
      {!isVertical && (
        <MacDock
          activeApp={activeApp}
          orcaRunning={frame >= 856}
          safariRunning={frame >= 1030}
        />
      )}

      {/* 8. Vector macOS Cursor + Click Ripples */}
      <MacCursorLayer frame={frame} fps={fps} cameraScale={cameraScale} />
    </div>
  );
};
