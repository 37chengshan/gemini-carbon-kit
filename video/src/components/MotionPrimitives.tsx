import React from 'react';
import {
  interpolate,
  interpolateColors,
  random,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {FONT_MONO, FONT_SANS, LIGHT_PALETTE, SHADOWS} from '../theme';

/* -------------------------------------------------------------------------- */
/* 1. Elastic Stagger Entrance (Spatial Spring + Clamped Optical Clarity)     */
/* -------------------------------------------------------------------------- */
export const ElasticIn: React.FC<{
  delay?: number;
  offsetY?: number;
  fromScale?: number;
  style?: React.CSSProperties;
  children: React.ReactNode;
}> = ({delay = 0, offsetY = 28, fromScale = 0.94, style, children}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const motion = spring({
    frame,
    fps,
    delay,
    config: {stiffness: 220, damping: 20, mass: 0.85},
  });

  const clarity = spring({
    frame,
    fps,
    delay,
    config: {stiffness: 250, damping: 28, mass: 0.8, overshootClamping: true},
  });

  const translateY = interpolate(motion, [0, 1], [offsetY, 0]);
  const scale = interpolate(motion, [0, 1], [fromScale, 1]);
  const opacity = interpolate(clarity, [0, 0.75], [0, 1], {extrapolateRight: 'clamp'});
  const blurPx = interpolate(clarity, [0, 0.85], [10, 0], {extrapolateRight: 'clamp'});

  return (
    <div
      style={{
        opacity,
        transform: `translate3d(0, ${translateY}px, 0) scale(${scale})`,
        filter: blurPx > 0.08 ? `blur(${blurPx.toFixed(2)}px)` : 'none',
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 2. Soft Tactile Pill Badge                                                 */
/* -------------------------------------------------------------------------- */
export const SoftBadge: React.FC<{
  text: string;
  tone?: 'blue' | 'green' | 'purple' | 'coral' | 'neutral';
  fontSize: number;
  dot?: boolean;
}> = ({text, tone = 'blue', fontSize, dot = true}) => {
  const map = {
    blue: {
      bg: LIGHT_PALETTE.blueTint,
      ring: LIGHT_PALETTE.blueRing,
      ink: LIGHT_PALETTE.blueInk,
      dotCol: LIGHT_PALETTE.blueVivid,
    },
    green: {
      bg: LIGHT_PALETTE.greenTint,
      ring: LIGHT_PALETTE.greenRing,
      ink: LIGHT_PALETTE.greenInk,
      dotCol: LIGHT_PALETTE.greenVivid,
    },
    purple: {
      bg: LIGHT_PALETTE.purpleTint,
      ring: LIGHT_PALETTE.purpleRing,
      ink: LIGHT_PALETTE.purpleInk,
      dotCol: LIGHT_PALETTE.purpleVivid,
    },
    coral: {
      bg: LIGHT_PALETTE.coralTint,
      ring: LIGHT_PALETTE.coralRing,
      ink: LIGHT_PALETTE.coralInk,
      dotCol: '#EF4444',
    },
    neutral: {
      bg: 'rgba(15, 23, 42, 0.05)',
      ring: 'rgba(15, 23, 42, 0.12)',
      ink: LIGHT_PALETTE.inkSecondary,
      dotCol: LIGHT_PALETTE.inkMuted,
    },
  }[tone];

  return (
    <div
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 12,
        padding: '10px 24px',
        borderRadius: 9999,
        background: `linear-gradient(180deg, rgba(255,255,255,0.72) 0%, rgba(255,255,255,0.2) 100%), ${map.bg}`,
        boxShadow: `inset 0 1px 0 rgba(255,255,255,0.9), 0 0 0 1.5px ${map.ring}, 0 4px 12px rgba(15,23,42,0.04)`,
        color: map.ink,
        fontSize,
        fontWeight: 650,
        letterSpacing: '-0.01em',
        lineHeight: 1.2,
      }}
    >
      {dot && (
        <span
          style={{
            width: 12,
            height: 12,
            borderRadius: '50%',
            backgroundColor: map.dotCol,
            boxShadow: `0 0 0 4px ${map.bg}`,
          }}
        />
      )}
      <span>{text}</span>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 3. 3D Flip Card (Pain Point Front -> Light Solution Back + Specular Sheen) */
/* -------------------------------------------------------------------------- */
export const FlipCard3D: React.FC<{
  flipFrame: number;
  width: number | string;
  height: number;
  radius?: number;
  front: React.ReactNode;
  back: React.ReactNode;
}> = ({flipFrame, width, height, radius = 32, front, back}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const flip = spring({
    frame,
    fps,
    delay: flipFrame,
    config: {stiffness: 135, damping: 18, mass: 1.05},
  });

  const rotateY = interpolate(flip, [0, 1], [0, 180]);
  const clamped = interpolate(flip, [0, 1], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const liftScale = interpolate(clamped, [0, 0.5, 1], [1, 1.075, 1]);
  const liftY = interpolate(clamped, [0, 0.5, 1], [0, -18, 0]);
  const sheenX = interpolate(clamped, [0.12, 0.88], [-125, 125], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const sheenAlpha = interpolate(clamped, [0.12, 0.5, 0.88], [0, 0.72, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const faceStyle: React.CSSProperties = {
    position: 'absolute',
    inset: 0,
    borderRadius: radius,
    backfaceVisibility: 'hidden',
    WebkitBackfaceVisibility: 'hidden',
    overflow: 'hidden',
    boxShadow: SHADOWS.hero,
    boxSizing: 'border-box',
  };

  const sheen = (
    <div
      style={{
        position: 'absolute',
        inset: '-25%',
        pointerEvents: 'none',
        opacity: sheenAlpha,
        transform: `translateX(${sheenX}%) rotate(18deg)`,
        background:
          'linear-gradient(90deg, transparent 28%, rgba(255,255,255,0.88) 50%, transparent 72%)',
      }}
    />
  );

  return (
    <div style={{width, height, perspective: '1600px', alignSelf: 'center'}}>
      <div
        style={{
          position: 'relative',
          width: '100%',
          height: '100%',
          transformStyle: 'preserve-3d',
          transform: `translateY(${liftY}px) scale(${liftScale}) rotateY(${rotateY}deg)`,
        }}
      >
        <div
          style={{
            ...faceStyle,
            backgroundColor: '#FFFDFD',
            transform: 'rotateY(0deg) translateZ(1px)',
          }}
        >
          {front}
          {sheen}
        </div>
        <div
          style={{
            ...faceStyle,
            backgroundColor: LIGHT_PALETTE.surfaceWhite,
            transform: 'rotateY(180deg) translateZ(1px)',
          }}
        >
          {back}
          {sheen}
        </div>
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 4. Pre-Tokenized status.json Light Typewriter + Row Highlight Pulse        */
/* -------------------------------------------------------------------------- */
interface JsonToken {
  text: string;
  kind: 'punct' | 'key' | 'strBlue' | 'strGreen' | 'plain';
  highlight?: boolean;
}

const RUNNING_TOKENS: JsonToken[] = [
  {text: '{\n', kind: 'punct'},
  {text: '  "id": ', kind: 'key'},
  {text: '"fix-42"', kind: 'strBlue'},
  {text: ',\n', kind: 'punct'},
  {text: '  "state": ', kind: 'key', highlight: true},
  {text: '"running"', kind: 'strBlue', highlight: true},
  {text: ',\n', kind: 'punct', highlight: true},
  {text: '  "step": ', kind: 'key'},
  {text: '"14/14 单测通过"', kind: 'strGreen'},
  {text: '\n}', kind: 'punct'},
];

const DONE_TOKENS: JsonToken[] = [
  {text: '{\n', kind: 'punct'},
  {text: '  "id": ', kind: 'key'},
  {text: '"fix-42"', kind: 'strBlue'},
  {text: ',\n', kind: 'punct'},
  {text: '  "state": ', kind: 'key', highlight: true},
  {text: '"done"', kind: 'strGreen', highlight: true},
  {text: ',\n', kind: 'punct', highlight: true},
  {text: '  "report": ', kind: 'key'},
  {text: '"fix-42.md"', kind: 'strGreen'},
  {text: '\n}', kind: 'punct'},
];

const TOKEN_COLORS: Record<JsonToken['kind'], string> = {
  punct: '#64748B',
  key: '#0F172A',
  strBlue: '#1967D2',
  strGreen: '#15803D',
  plain: '#334155',
};

export const StatusJsonTypewriter: React.FC<{
  localFrame: number;
  switchToDoneFrame: number;
  codeFontSize: number;
  badgeFontSize: number;
}> = ({localFrame, switchToDoneFrame, codeFontSize, badgeFontSize}) => {
  const {fps} = useVideoConfig();
  const isDone = localFrame >= switchToDoneFrame;
  const activeTokens = isDone ? DONE_TOKENS : RUNNING_TOKENS;
  const totalChars = activeTokens.reduce((sum, t) => sum + t.text.length, 0);

  const typeLocal = isDone ? localFrame - switchToDoneFrame : localFrame;
  const typeDuration = isDone ? 36 : 58;
  const visibleChars = Math.floor(
    interpolate(typeLocal, [6, 6 + typeDuration], [0, totalChars], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    })
  );

  const isTyping = typeLocal >= 6 && typeLocal < 6 + typeDuration;
  const blinkCycle = Math.floor(Math.max(0, localFrame) / Math.round(fps * 0.25));
  const cursorOpacity = isTyping ? 1 : blinkCycle % 2 === 0 ? 1 : 0;

  const donePop = spring({
    frame: localFrame,
    fps,
    delay: switchToDoneFrame,
    config: {stiffness: 220, damping: 18, mass: 0.8},
  });

  const lineHeightPx = Math.round(codeFontSize * 1.48);
  let consumed = 0;

  return (
    <div
      style={{
        flex: 1,
        backgroundColor: LIGHT_PALETTE.surfaceWhite,
        borderRadius: 30,
        boxShadow: isDone
          ? `${SHADOWS.hero}, 0 0 0 2px rgba(52, 168, 83, 0.35)`
          : SHADOWS.hero,
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        transform: `scale(${interpolate(donePop, [0, 0.5, 1], [1, 1.02, 1])})`,
      }}
    >
      {/* Clean macOS/Vercel Light Editor Top Bar */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '20px 30px',
          backgroundColor: LIGHT_PALETTE.surfaceSunken,
          borderBottom: `1px solid ${LIGHT_PALETTE.hairline}`,
        }}
      >
        <div style={{display: 'flex', alignItems: 'center', gap: 12}}>
          <span style={{width: 14, height: 14, borderRadius: '50%', backgroundColor: '#FCA5A5'}} />
          <span style={{width: 14, height: 14, borderRadius: '50%', backgroundColor: '#FCD34D'}} />
          <span style={{width: 14, height: 14, borderRadius: '50%', backgroundColor: '#6EE7B7'}} />
          <span
            style={{
              marginLeft: 12,
              fontFamily: FONT_MONO,
              fontSize: badgeFontSize,
              fontWeight: 650,
              color: LIGHT_PALETTE.inkSecondary,
            }}
          >
            fix-42.status.json
          </span>
        </div>
        <SoftBadge
          text={isDone ? 'STATE · DONE' : 'TYPING LIVE'}
          tone={isDone ? 'green' : 'blue'}
          fontSize={Math.max(26, badgeFontSize - 2)}
        />
      </div>

      {/* Syntax-Highlighted JSON Body */}
      <div style={{position: 'relative', padding: '30px 36px', flex: 1}}>
        {/* Highlight bar behind line 3 ("state": ...) */}
        <div
          style={{
            position: 'absolute',
            left: 18,
            right: 18,
            top: 30 + lineHeightPx * 2,
            height: lineHeightPx,
            borderRadius: 12,
            backgroundColor: isDone
              ? 'rgba(52, 168, 83, 0.12)'
              : 'rgba(66, 133, 244, 0.09)',
            borderLeft: `4px solid ${isDone ? LIGHT_PALETTE.greenVivid : LIGHT_PALETTE.blueVivid}`,
          }}
        />
        <pre
          style={{
            position: 'relative',
            margin: 0,
            fontFamily: FONT_MONO,
            fontSize: codeFontSize,
            lineHeight: `${lineHeightPx}px`,
            whiteSpace: 'pre-wrap',
          }}
        >
          {activeTokens.map((tok, i) => {
            const start = consumed;
            consumed += tok.text.length;
            if (visibleChars <= start) return null;
            const textSlice = tok.text.slice(0, Math.min(tok.text.length, visibleChars - start));
            return (
              <span
                key={i}
                style={{
                  color: TOKEN_COLORS[tok.kind],
                  fontWeight: tok.highlight ? 700 : 550,
                }}
              >
                {textSlice}
              </span>
            );
          })}
          <span
            style={{
              display: 'inline-block',
              width: 4,
              height: Math.round(codeFontSize * 0.92),
              verticalAlign: 'text-bottom',
              marginLeft: 3,
              borderRadius: 2,
              backgroundColor: isDone ? LIGHT_PALETTE.greenVivid : LIGHT_PALETTE.blueVivid,
              opacity: cursorOpacity,
            }}
          />
        </pre>
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 5. 3-Second Countdown Ring + Tabular Pop + Dual Zero-Crossing Ripples      */
/* -------------------------------------------------------------------------- */
export const CountdownRing3s: React.FC<{
  localFrame: number;
  size?: number;
}> = ({localFrame, size = 300}) => {
  const {fps} = useVideoConfig();
  const totalFrames = 3 * fps; // 90 frames = 3.0s
  const strokeWidth = 18;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;

  const remaining = interpolate(localFrame, [0, totalFrames], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const dashOffset = circumference * (1 - remaining);
  const ringColor = interpolateColors(
    remaining,
    [0, 0.45, 1],
    [LIGHT_PALETTE.greenVivid, LIGHT_PALETTE.purpleVivid, LIGHT_PALETTE.blueVivid]
  );

  const isZero = localFrame >= totalFrames;
  const displaySec = isZero
    ? '0.0s'
    : `${Math.max(0, ((totalFrames - localFrame) / fps)).toFixed(1)}s`;
  const tickFrame = isZero ? localFrame - totalFrames : localFrame % fps;

  const tickPop = spring({
    frame: tickFrame,
    fps,
    config: {stiffness: 320, damping: 18, mass: 0.65},
  });
  const digitScale = interpolate(tickPop, [0, 0.5, 1], [0.88, 1.09, 1]);

  const renderRipple = (stagger: number) => {
    const zf = localFrame - totalFrames - stagger;
    if (zf < 0) return null;
    const rp = spring({
      frame: zf,
      fps,
      config: {stiffness: 115, damping: 22, mass: 1, overshootClamping: true},
    });
    return (
      <circle
        key={stagger}
        cx={size / 2}
        cy={size / 2}
        r={radius}
        fill="none"
        stroke={LIGHT_PALETTE.greenVivid}
        strokeWidth={interpolate(rp, [0, 1], [10, 1])}
        opacity={interpolate(rp, [0, 0.2, 1], [0, 0.65, 0])}
        style={{
          transformOrigin: '50% 50%',
          transform: `scale(${interpolate(rp, [0, 1], [1, 1.55])})`,
        }}
      />
    );
  };

  return (
    <div
      style={{
        position: 'relative',
        width: size,
        height: size,
        backgroundColor: LIGHT_PALETTE.surfaceWhite,
        borderRadius: '50%',
        boxShadow: SHADOWS.hero,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
      }}
    >
      <svg width={size} height={size} style={{position: 'absolute', inset: 0, overflow: 'visible'}}>
        {renderRipple(0)}
        {renderRipple(6)}
        <g style={{transformOrigin: '50% 50%', transform: 'rotate(-90deg)'}}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="#E2E8F0"
            strokeWidth={strokeWidth}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={ringColor}
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
          />
        </g>
      </svg>

      <div style={{textAlign: 'center', transform: `scale(${digitScale})`}}>
        <div
          style={{
            fontFamily: FONT_MONO,
            fontVariantNumeric: 'tabular-nums',
            fontSize: Math.round(size * 0.22),
            fontWeight: 800,
            letterSpacing: '-0.03em',
            color: isZero ? LIGHT_PALETTE.greenInk : LIGHT_PALETTE.inkPrimary,
          }}
        >
          {isZero ? 'WAKE!' : displaySec}
        </div>
        <div
          style={{
            marginTop: 4,
            fontSize: Math.round(size * 0.105),
            fontWeight: 650,
            color: LIGHT_PALETTE.inkMuted,
          }}
        >
          gemwatch 轮询
        </div>
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 6. Webhook Light-Beam Connector (Native SVG pathLength=1 Comet + Halos)    */
/* -------------------------------------------------------------------------- */
export const WebhookBeamLink: React.FC<{
  localFrame: number;
  isVertical: boolean;
}> = ({localFrame, isVertical}) => {
  const {fps} = useVideoConfig();
  const cycle = 44;
  const lf = localFrame % cycle;

  const beam = spring({
    frame: lf,
    fps,
    delay: 2,
    config: {stiffness: 140, damping: 24, mass: 0.9, overshootClamping: true},
  });

  // With pathLength=1, beamLen=0.32 travels from +0.32 to -1.0
  const beamLen = 0.32;
  const dashOffset = interpolate(beam, [0, 1], [beamLen, -1]);

  const srcKick = spring({frame: lf, fps, config: {stiffness: 280, damping: 16, mass: 0.6}});
  const dstKick = spring({
    frame: lf,
    fps,
    delay: 15,
    config: {stiffness: 260, damping: 14, mass: 0.7},
  });

  const srcScale = 1 + interpolate(srcKick, [0, 0.5, 1], [0, 0.32, 0]);
  const dstScale = 1 + interpolate(dstKick, [0, 0.5, 1], [0, 0.38, 0]);

  if (isVertical) {
    const pathD = 'M 120 28 C 120 90, 120 110, 120 172';
    return (
      <svg width={240} height={200} style={{alignSelf: 'center', overflow: 'visible'}}>
        <defs>
          <linearGradient id="beamGradV" x1="0%" y1="0%" x2="0%" y2="100%">
            <stop offset="0%" stopColor={LIGHT_PALETTE.blueVivid} stopOpacity={0.15} />
            <stop offset="60%" stopColor={LIGHT_PALETTE.purpleVivid} stopOpacity={0.95} />
            <stop offset="100%" stopColor={LIGHT_PALETTE.greenVivid} stopOpacity={1} />
          </linearGradient>
        </defs>
        <path d={pathD} pathLength={1} fill="none" stroke="#CBD5E1" strokeWidth={5} strokeDasharray="0.06 0.06" />
        <path
          d={pathD}
          pathLength={1}
          fill="none"
          stroke="url(#beamGradV)"
          strokeWidth={16}
          strokeLinecap="round"
          strokeDasharray={`${beamLen} 2`}
          strokeDashoffset={dashOffset}
          opacity={0.35}
        />
        <path
          d={pathD}
          pathLength={1}
          fill="none"
          stroke="url(#beamGradV)"
          strokeWidth={7}
          strokeLinecap="round"
          strokeDasharray={`${beamLen} 2`}
          strokeDashoffset={dashOffset}
        />
        <g transform="translate(120, 28)">
          <circle r={26} fill="rgba(66,133,244,0.18)" transform={`scale(${srcScale})`} />
          <circle r={13} fill="#FFFFFF" stroke={LIGHT_PALETTE.blueVivid} strokeWidth={5} />
        </g>
        <g transform="translate(120, 172)">
          <circle r={28} fill="rgba(52,168,83,0.22)" transform={`scale(${dstScale})`} />
          <circle r={13} fill="#FFFFFF" stroke={LIGHT_PALETTE.greenVivid} strokeWidth={5} />
        </g>
      </svg>
    );
  }

  const pathD = 'M 36 110 C 145 110, 175 46, 284 46';
  return (
    <svg width={320} height={156} style={{alignSelf: 'center', overflow: 'visible', flexShrink: 0}}>
      <defs>
        <linearGradient id="beamGradH" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor={LIGHT_PALETTE.blueVivid} stopOpacity={0.15} />
          <stop offset="60%" stopColor={LIGHT_PALETTE.purpleVivid} stopOpacity={0.95} />
          <stop offset="100%" stopColor={LIGHT_PALETTE.greenVivid} stopOpacity={1} />
        </linearGradient>
      </defs>
      <path d={pathD} pathLength={1} fill="none" stroke="#CBD5E1" strokeWidth={4} strokeDasharray="0.05 0.05" />
      <path
        d={pathD}
        pathLength={1}
        fill="none"
        stroke="url(#beamGradH)"
        strokeWidth={14}
        strokeLinecap="round"
        strokeDasharray={`${beamLen} 2`}
        strokeDashoffset={dashOffset}
        opacity={0.35}
      />
      <path
        d={pathD}
        pathLength={1}
        fill="none"
        stroke="url(#beamGradH)"
        strokeWidth={6}
        strokeLinecap="round"
        strokeDasharray={`${beamLen} 2`}
        strokeDashoffset={dashOffset}
      />
      <g transform="translate(36, 110)">
        <circle r={24} fill="rgba(66,133,244,0.18)" transform={`scale(${srcScale})`} />
        <circle r={12} fill="#FFFFFF" stroke={LIGHT_PALETTE.blueVivid} strokeWidth={4.5} />
      </g>
      <g transform="translate(284, 46)">
        <circle r={26} fill="rgba(52,168,83,0.22)" transform={`scale(${dstScale})`} />
        <circle r={12} fill="#FFFFFF" stroke={LIGHT_PALETTE.greenVivid} strokeWidth={4.5} />
      </g>
    </svg>
  );
};

/* -------------------------------------------------------------------------- */
/* 7. GitHub PR #128 Card Morphing Blue Spinner -> Emerald Check + Particles  */
/* -------------------------------------------------------------------------- */
export const PrMergedHeroCard: React.FC<{
  localFrame: number;
  switchFrame?: number;
  titleSize: number;
  bodySize: number;
  badgeSize: number;
}> = ({localFrame, switchFrame = 32, titleSize, bodySize, badgeSize}) => {
  const {fps} = useVideoConfig();
  const isGreen = localFrame >= switchFrame;
  const spinnerDeg = (localFrame / fps) * 360;

  const colorSpring = spring({
    frame: localFrame,
    fps,
    delay: switchFrame,
    config: {stiffness: 170, damping: 24, mass: 1, overshootClamping: true},
  });

  const cardBg = interpolateColors(colorSpring, [0, 1], ['#FFFFFF', '#F7FEFA']);
  const ringCol = interpolateColors(
    colorSpring,
    [0, 1],
    ['rgba(66, 133, 244, 0.25)', 'rgba(52, 168, 83, 0.45)']
  );

  const badgePop = spring({
    frame: localFrame,
    fps,
    delay: switchFrame,
    config: {stiffness: 300, damping: 15, mass: 0.72},
  });

  const checkDraw = spring({
    frame: localFrame,
    fps,
    delay: switchFrame + 3,
    config: {stiffness: 240, damping: 22, mass: 0.75, overshootClamping: true},
  });

  const burst = spring({
    frame: localFrame,
    fps,
    delay: switchFrame,
    config: {stiffness: 125, damping: 20, mass: 0.85, overshootClamping: true},
  });

  return (
    <div
      style={{
        width: '100%',
        backgroundColor: cardBg,
        borderRadius: 34,
        boxShadow: `${SHADOWS.hero}, 0 0 0 2px ${ringCol}`,
        padding: '38px 44px',
        display: 'flex',
        flexDirection: 'column',
        gap: 28,
        fontFamily: FONT_SANS,
        boxSizing: 'border-box',
      }}
    >
      {/* Top Row: Animated Status Icon + PR Title */}
      <div style={{display: 'flex', alignItems: 'center', gap: 28}}>
        <div style={{position: 'relative', width: 92, height: 92, flexShrink: 0}}>
          {/* Expanding green celebration halo */}
          {isGreen && (
            <div
              style={{
                position: 'absolute',
                inset: -8,
                borderRadius: '50%',
                border: `3px solid ${LIGHT_PALETTE.greenVivid}`,
                opacity: interpolate(burst, [0, 0.2, 1], [0, 0.85, 0]),
                transform: `scale(${interpolate(burst, [0, 1], [0.85, 1.75])})`,
              }}
            />
          )}

          {/* 8 deterministic celebratory particles */}
          {isGreen &&
            Array.from({length: 8}).map((_, idx) => {
              const angle = (idx / 8) * Math.PI * 2 + (random(`pr-ang-${idx}`) - 0.5) * 0.3;
              const dist = (56 + random(`pr-dist-${idx}`) * 24) * burst;
              const px = Math.cos(angle) * dist;
              const py = Math.sin(angle) * dist;
              const dotCol = idx % 2 === 0 ? LIGHT_PALETTE.greenVivid : LIGHT_PALETTE.blueVivid;
              return (
                <div
                  key={idx}
                  style={{
                    position: 'absolute',
                    left: '50%',
                    top: '50%',
                    width: 10,
                    height: 10,
                    marginLeft: -5,
                    marginTop: -5,
                    borderRadius: '50%',
                    backgroundColor: dotCol,
                    opacity: interpolate(burst, [0, 0.25, 1], [0, 1, 0]),
                    transform: `translate(${px}px, ${py}px)`,
                  }}
                />
              );
            })}

          {/* Icon circle */}
          {!isGreen ? (
            <svg width={92} height={92} viewBox="0 0 92 92">
              <circle cx={46} cy={46} r={40} fill={LIGHT_PALETTE.blueSoft} />
              <circle
                cx={46}
                cy={46}
                r={34}
                fill="none"
                stroke={LIGHT_PALETTE.blueVivid}
                strokeWidth={7}
                strokeLinecap="round"
                strokeDasharray="110 120"
                style={{
                  transformOrigin: '46px 46px',
                  transform: `rotate(${spinnerDeg}deg)`,
                }}
              />
            </svg>
          ) : (
            <div
              style={{
                width: 92,
                height: 92,
                borderRadius: 26,
                background: 'linear-gradient(135deg, #34A853 0%, #16A34A 100%)',
                boxShadow: '0 14px 30px -6px rgba(22, 163, 74, 0.45)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                transform: `scale(${badgePop})`,
              }}
            >
              <svg width={52} height={52} viewBox="0 0 28 28">
                <path
                  d="M 5.5 14.5 L 11.5 20.5 L 22.5 8.5"
                  pathLength={1}
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth={3.6}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeDasharray="1 1"
                  strokeDashoffset={1 - checkDraw}
                />
              </svg>
            </div>
          )}
        </div>

        <div style={{flex: 1}}>
          <div style={{display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap'}}>
            <SoftBadge
              text={isGreen ? 'PR #128 · READY & GREEN' : 'PR #128 · CHECKS RUNNING'}
              tone={isGreen ? 'green' : 'blue'}
              fontSize={badgeSize}
            />
            <span
              style={{
                fontFamily: FONT_MONO,
                fontSize: badgeSize,
                fontWeight: 650,
                color: LIGHT_PALETTE.greenInk,
              }}
            >
              +184 −19 · 14/14 checks
            </span>
          </div>
          <div
            style={{
              marginTop: 10,
              fontSize: titleSize,
              fontWeight: 750,
              letterSpacing: '-0.02em',
              color: LIGHT_PALETTE.inkPrimary,
              lineHeight: 1.18,
            }}
          >
            Fix Retry Idempotency Race
          </div>
        </div>
      </div>

      {/* Bottom Orchestrator Loop Pills */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: 18,
          paddingTop: 22,
          borderTop: `1px solid ${LIGHT_PALETTE.hairline}`,
          fontSize: bodySize,
          fontWeight: 600,
          color: LIGHT_PALETTE.inkSecondary,
        }}
      >
        <div
          style={{
            flex: 1,
            minWidth: 320,
            backgroundColor: LIGHT_PALETTE.surfaceSunken,
            borderRadius: 20,
            padding: '18px 26px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <span>自动推送分支与报告</span>
          <span style={{fontFamily: FONT_MONO, color: LIGHT_PALETTE.blueInk, fontWeight: 700}}>
            fix/42 → main
          </span>
        </div>
        <div
          style={{
            flex: 1,
            minWidth: 320,
            backgroundColor: isGreen ? LIGHT_PALETTE.greenSoft : LIGHT_PALETTE.surfaceSunken,
            borderRadius: 20,
            padding: '18px 26px',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <span>释放并发槽位</span>
          <span style={{fontFamily: FONT_MONO, color: LIGHT_PALETTE.greenInk, fontWeight: 700}}>
            gemtask ack ✓
          </span>
        </div>
      </div>
    </div>
  );
};
