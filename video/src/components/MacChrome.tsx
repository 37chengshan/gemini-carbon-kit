import React from 'react';
import {spring} from 'remotion';
import {
  DESKTOP_THEME,
  FONT_MONO,
  FONT_SANS,
  MAC_SHADOWS,
  STAGE_HEIGHT,
  STAGE_WIDTH,
  safeInterpolate,
} from '../theme';

export type AppId = 'finder' | 'terminal' | 'gemini' | 'code' | 'orca' | 'safari';

const APP_LABELS: Record<AppId, string> = {
  finder: 'Finder',
  terminal: 'Terminal',
  gemini: 'Gemini',
  code: 'Code',
  orca: 'Orca',
  safari: 'Safari',
};

export const MacWallpaper: React.FC<{frame: number}> = ({frame}) => {
  // Subtle organic ambient drift (imperceptible studio light breathing, zero grid lines)
  const shiftX = safeInterpolate(frame, [0, 1350], [0, 6]);
  const shiftY = safeInterpolate(frame, [0, 1350], [0, -4]);

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        background: `linear-gradient(135deg, ${DESKTOP_THEME.wallpaperBase} 0%, ${DESKTOP_THEME.wallpaperWarm} 54%, #E9EEF6 100%)`,
        overflow: 'hidden',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: '-12%',
          backgroundImage: [
            `radial-gradient(ellipse 56% 50% at ${18 + shiftX}% ${20 + shiftY}%, ${DESKTOP_THEME.wallpaperBlueGlow} 0%, transparent 68%)`,
            `radial-gradient(ellipse 52% 48% at ${84 - shiftX}% ${78 - shiftY}%, ${DESKTOP_THEME.wallpaperPeachGlow} 0%, transparent 66%)`,
            `radial-gradient(ellipse 46% 42% at 68% 18%, ${DESKTOP_THEME.wallpaperMintGlow} 0%, transparent 64%)`,
            'radial-gradient(ellipse 60% 45% at 50% 50%, rgba(255, 255, 255, 0.52) 0%, transparent 72%)',
          ].join(', '),
        }}
      />
      {/* Anti-banding fine paper grain via inline SVG turbulence */}
      <svg
        width={STAGE_WIDTH}
        height={STAGE_HEIGHT}
        style={{position: 'absolute', inset: 0, opacity: 0.028, mixBlendMode: 'overlay'}}
      >
        <filter id="mac-studio-grain">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.82"
            numOctaves={3}
            stitchTiles="stitch"
          />
        </filter>
        <rect width="100%" height="100%" filter="url(#mac-studio-grain)" />
      </svg>
    </div>
  );
};

export const MacMenuBar: React.FC<{
  activeApp: AppId;
  watchStatusText: string;
  watchHighlight?: boolean;
}> = ({activeApp, watchStatusText, watchHighlight = false}) => {
  return (
    <div
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        right: 0,
        height: 28,
        padding: '0 16px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        backgroundColor: 'rgba(255, 255, 255, 0.72)',
        backdropFilter: 'blur(20px) saturate(180%)',
        WebkitBackdropFilter: 'blur(20px) saturate(180%)',
        borderBottom: '1px solid rgba(15, 23, 42, 0.06)',
        fontFamily: FONT_SANS,
        fontSize: 12.5,
        color: DESKTOP_THEME.inkPrimary,
        zIndex: 60,
        userSelect: 'none',
      }}
    >
      {/* Left macOS menu items */}
      <div style={{display: 'flex', alignItems: 'center', gap: 16}}>
        {/* Minimalist workstation mark */}
        <svg width={13} height={13} viewBox="0 0 16 16" style={{opacity: 0.88}}>
          <circle cx={8} cy={8} r={6} fill={DESKTOP_THEME.inkPrimary} />
          <circle cx={8} cy={8} r={2.3} fill="#FFFFFF" />
        </svg>
        <span style={{fontWeight: 700, letterSpacing: '-0.01em'}}>
          {APP_LABELS[activeApp]}
        </span>
        {['File', 'Edit', 'View', 'Window', 'Help'].map((item) => (
          <span key={item} style={{fontWeight: 450, color: DESKTOP_THEME.inkSecondary}}>
            {item}
          </span>
        ))}
      </div>

      {/* Right macOS status bar items */}
      <div style={{display: 'flex', alignItems: 'center', gap: 14, fontSize: 12}}>
        {/* Live gemwatch menubar daemon pill */}
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            padding: '2px 8px',
            borderRadius: 999,
            backgroundColor: watchHighlight
              ? 'rgba(22, 163, 74, 0.14)'
              : 'rgba(15, 23, 42, 0.055)',
            color: watchHighlight ? '#15803D' : DESKTOP_THEME.inkSecondary,
            fontFamily: FONT_MONO,
            fontSize: 11,
            fontWeight: 600,
          }}
        >
          <span
            style={{
              width: 6,
              height: 6,
              borderRadius: '50%',
              backgroundColor: watchHighlight ? '#16A34A' : '#2563EB',
            }}
          />
          <span>{watchStatusText}</span>
        </div>

        {/* Wi-Fi icon */}
        <svg width={14} height={12} viewBox="0 0 16 13" fill="none">
          <path
            d="M1.5 4.5C5.2 1.4 10.8 1.4 14.5 4.5M4.2 7.3C6.5 5.4 9.5 5.4 11.8 7.3M7.9 10.4H8.1"
            stroke={DESKTOP_THEME.inkPrimary}
            strokeWidth={1.5}
            strokeLinecap="round"
          />
        </svg>

        {/* Battery icon */}
        <div style={{display: 'inline-flex', alignItems: 'center', gap: 2}}>
          <div
            style={{
              width: 20,
              height: 10,
              borderRadius: 3,
              border: `1.2px solid ${DESKTOP_THEME.inkSecondary}`,
              padding: 1.5,
              boxSizing: 'border-box',
            }}
          >
            <div
              style={{
                width: '86%',
                height: '100%',
                borderRadius: 1,
                backgroundColor: DESKTOP_THEME.inkPrimary,
              }}
            />
          </div>
        </div>

        <span style={{fontWeight: 500, fontVariantNumeric: 'tabular-nums'}}>
          Thu Dec 3  01:04
        </span>
      </div>
    </div>
  );
};

const DockIcon: React.FC<{
  app: AppId;
  active: boolean;
  running: boolean;
}> = ({app, active, running}) => {
  const configs: Record<AppId, {bg: string; glyph: React.ReactNode}> = {
    finder: {
      bg: 'linear-gradient(180deg, #60A5FA 0%, #2563EB 100%)',
      glyph: (
        <svg width={20} height={20} viewBox="0 0 24 24" fill="none">
          <path d="M8 8V10M16 8V10" stroke="#FFF" strokeWidth={2.2} strokeLinecap="round" />
          <path
            d="M7.5 15.2C9.2 17 14.8 17 16.5 15.2"
            stroke="#FFF"
            strokeWidth={2}
            strokeLinecap="round"
          />
          <path d="M12 5V14.5H10.5" stroke="#DBEAFE" strokeWidth={1.6} strokeLinecap="round" />
        </svg>
      ),
    },
    terminal: {
      bg: 'linear-gradient(180deg, #334155 0%, #0F172A 100%)',
      glyph: (
        <span style={{fontFamily: FONT_MONO, fontSize: 12, fontWeight: 700, color: '#F8FAFC'}}>
          &gt;_
        </span>
      ),
    },
    gemini: {
      bg: 'linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%)',
      glyph: (
        <svg width={20} height={20} viewBox="0 0 24 24">
          <defs>
            <linearGradient id="dock-gem-g" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#2563EB" />
              <stop offset="55%" stopColor="#7C3AED" />
              <stop offset="100%" stopColor="#16A34A" />
            </linearGradient>
          </defs>
          <path
            d="M12 2.5C12.7 8.1 15.9 11.3 21.5 12C15.9 12.7 12.7 15.9 12 21.5C11.3 15.9 8.1 12.7 2.5 12C8.1 11.3 11.3 8.1 12 2.5Z"
            fill="url(#dock-gem-g)"
          />
        </svg>
      ),
    },
    code: {
      bg: 'linear-gradient(180deg, #FFFFFF 0%, #E2E8F0 100%)',
      glyph: (
        <span style={{fontFamily: FONT_MONO, fontSize: 12, fontWeight: 800, color: '#2563EB'}}>
          {'{}'}
        </span>
      ),
    },
    orca: {
      bg: 'linear-gradient(135deg, #10B981 0%, #059669 100%)',
      glyph: (
        <svg width={18} height={18} viewBox="0 0 24 24" fill="none">
          <circle cx={12} cy={12} r={7} stroke="#FFFFFF" strokeWidth={2.2} />
          <circle cx={12} cy={12} r={2.5} fill="#FFFFFF" />
        </svg>
      ),
    },
    safari: {
      bg: 'linear-gradient(180deg, #38BDF8 0%, #0284C7 100%)',
      glyph: (
        <svg width={19} height={19} viewBox="0 0 24 24" fill="none">
          <circle cx={12} cy={12} r={8.5} stroke="#FFFFFF" strokeWidth={1.8} />
          <polygon points="15.8,8.2 13.3,13.3 8.2,15.8 10.7,10.7" fill="#FFFFFF" />
        </svg>
      ),
    },
  };

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        gap: 4,
        transform: active ? 'translateY(-3px) scale(1.06)' : 'none',
      }}
    >
      <div
        style={{
          width: 36,
          height: 36,
          borderRadius: 9,
          background: configs[app].bg,
          boxShadow:
            'inset 0 1px 0 rgba(255,255,255,0.55), 0 2px 6px rgba(15,23,42,0.16), 0 0 0 0.5px rgba(15,23,42,0.10)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        {configs[app].glyph}
      </div>
      <span
        style={{
          width: 4,
          height: 4,
          borderRadius: '50%',
          backgroundColor: running ? 'rgba(15, 23, 42, 0.55)' : 'transparent',
        }}
      />
    </div>
  );
};

export const MacDock: React.FC<{
  activeApp: AppId;
  orcaRunning: boolean;
  safariRunning: boolean;
}> = ({activeApp, orcaRunning, safariRunning}) => {
  const items: Array<{id: AppId; running: boolean}> = [
    {id: 'finder', running: true},
    {id: 'terminal', running: true},
    {id: 'gemini', running: true},
    {id: 'code', running: true},
    {id: 'orca', running: orcaRunning},
    {id: 'safari', running: safariRunning},
  ];

  return (
    <div
      style={{
        position: 'absolute',
        bottom: 10,
        left: '50%',
        transform: 'translateX(-50%)',
        padding: '6px 12px 4px',
        borderRadius: 16,
        backgroundColor: 'rgba(255, 255, 255, 0.66)',
        backdropFilter: 'blur(22px) saturate(180%)',
        WebkitBackdropFilter: 'blur(22px) saturate(180%)',
        boxShadow: MAC_SHADOWS.dock,
        display: 'flex',
        alignItems: 'center',
        gap: 10,
        zIndex: 55,
      }}
    >
      {items.map((it) => (
        <DockIcon
          key={it.id}
          app={it.id}
          active={activeApp === it.id}
          running={it.running}
        />
      ))}
    </div>
  );
};

export const MacWindow: React.FC<{
  x: number;
  y: number;
  width: number;
  height: number;
  title: string;
  subtitle?: string;
  active: boolean;
  zIndex: number;
  opacity?: number;
  scale?: number;
  rightSlot?: React.ReactNode;
  headerBg?: string;
  bodyBg?: string;
  children: React.ReactNode;
}> = ({
  x,
  y,
  width,
  height,
  title,
  subtitle,
  active,
  zIndex,
  opacity = 1,
  scale = 1,
  rightSlot,
  headerBg,
  bodyBg = DESKTOP_THEME.windowBg,
  children,
}) => {
  if (opacity <= 0.005) {
    return null;
  }

  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        width,
        height,
        zIndex,
        opacity,
        transform: scale !== 1 ? `scale(${scale})` : undefined,
        transformOrigin: '50% 50%',
        borderRadius: 14,
        backgroundColor: bodyBg,
        boxShadow: active ? MAC_SHADOWS.windowActive : MAC_SHADOWS.windowInactive,
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        fontFamily: FONT_SANS,
        filter: active ? 'none' : 'saturate(0.92)',
      }}
    >
      {/* Authentic 38px macOS Frosted Window Titlebar */}
      <div
        style={{
          height: 38,
          padding: '0 14px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          backgroundColor:
            headerBg ?? (active ? DESKTOP_THEME.titlebarActive : DESKTOP_THEME.titlebarInactive),
          borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
          flexShrink: 0,
        }}
      >
        {/* 12px Traffic Lights (8px gap) */}
        <div style={{display: 'flex', alignItems: 'center', gap: 8, minWidth: 90}}>
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              backgroundColor: active ? DESKTOP_THEME.trafficRed : DESKTOP_THEME.trafficMuted,
              boxShadow: active ? 'inset 0 0 0 0.5px rgba(0,0,0,0.15)' : 'none',
            }}
          />
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              backgroundColor: active ? DESKTOP_THEME.trafficYellow : DESKTOP_THEME.trafficMuted,
              boxShadow: active ? 'inset 0 0 0 0.5px rgba(0,0,0,0.15)' : 'none',
            }}
          />
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: '50%',
              backgroundColor: active ? DESKTOP_THEME.trafficGreen : DESKTOP_THEME.trafficMuted,
              boxShadow: active ? 'inset 0 0 0 0.5px rgba(0,0,0,0.15)' : 'none',
            }}
          />
        </div>

        {/* Center Window Title */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 8,
            fontSize: 12.5,
            fontWeight: 600,
            color: active ? DESKTOP_THEME.inkPrimary : DESKTOP_THEME.inkMuted,
            letterSpacing: '-0.01em',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
          }}
        >
          <span>{title}</span>
          {subtitle && (
            <span
              style={{
                fontFamily: FONT_MONO,
                fontSize: 11.5,
                fontWeight: 500,
                color: DESKTOP_THEME.inkMuted,
              }}
            >
              {subtitle}
            </span>
          )}
        </div>

        {/* Optional Right Toolbar Slot */}
        <div style={{minWidth: 90, display: 'flex', justifyContent: 'flex-end'}}>
          {rightSlot}
        </div>
      </div>

      {/* Window Content Body */}
      <div style={{flex: 1, position: 'relative', overflow: 'hidden', display: 'flex'}}>
        {children}
      </div>
    </div>
  );
};

export const MacNotificationBanner: React.FC<{
  frame: number;
  fps: number;
  enterFrame: number;
  exitFrame: number;
}> = ({frame, fps, enterFrame, exitFrame}) => {
  if (frame < enterFrame || frame > exitFrame + 20) {
    return null;
  }

  const inP = spring({
    frame: frame - enterFrame,
    fps,
    config: {mass: 0.85, stiffness: 210, damping: 21},
  });
  const outP =
    frame > exitFrame
      ? safeInterpolate(frame, [exitFrame, exitFrame + 16], [0, 1])
      : 0;

  const translateX = safeInterpolate(inP, [0, 1], [380, 0]) + outP * 380;
  const opacity = safeInterpolate(inP, [0, 0.4], [0, 1]) * (1 - outP);

  return (
    <div
      style={{
        position: 'absolute',
        top: 40,
        right: 18,
        width: 344,
        padding: '11px 14px',
        borderRadius: 14,
        backgroundColor: 'rgba(255, 255, 255, 0.88)',
        backdropFilter: 'blur(22px) saturate(180%)',
        WebkitBackdropFilter: 'blur(22px) saturate(180%)',
        boxShadow: MAC_SHADOWS.notification,
        display: 'flex',
        alignItems: 'center',
        gap: 11,
        transform: `translate3d(${translateX}px, 0, 0)`,
        opacity,
        zIndex: 75,
        fontFamily: FONT_SANS,
      }}
    >
      <div
        style={{
          width: 34,
          height: 34,
          borderRadius: 9,
          background: 'linear-gradient(135deg, #10B981 0%, #059669 100%)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexShrink: 0,
        }}
      >
        <svg width={18} height={18} viewBox="0 0 24 24" fill="none">
          <path
            d="M5 12.5L10 17.5L19 7.5"
            stroke="#FFFFFF"
            strokeWidth={2.5}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>
      <div style={{flex: 1, minWidth: 0}}>
        <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
          <span style={{fontSize: 12.5, fontWeight: 700, color: DESKTOP_THEME.inkPrimary}}>
            Orca Orchestrator
          </span>
          <span style={{fontSize: 10.5, color: DESKTOP_THEME.inkSubtle}}>now</span>
        </div>
        <div
          style={{
            marginTop: 2,
            fontSize: 11.5,
            color: DESKTOP_THEME.inkSecondary,
            lineHeight: 1.35,
          }}
        >
          Webhook wake: <span style={{fontFamily: FONT_MONO, fontWeight: 600}}>fix-42 done</span> ·
          pushing branch &amp; opening PR
        </div>
      </div>
    </div>
  );
};
