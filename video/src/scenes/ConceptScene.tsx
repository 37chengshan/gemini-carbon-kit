import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {
  FONT_MONO,
  FONT_SANS,
  LIGHT_PALETTE,
  SHADOWS,
  VideoOrientation,
  getLayoutMetrics,
} from '../theme';
import {ElasticIn, FlipCard3D, SoftBadge} from '../components/MotionPrimitives';

interface PillarSpec {
  id: string;
  tag: string;
  title: string;
  desc: string;
  code: string;
  tone: 'blue' | 'green' | 'purple';
  accent: string;
  tint: string;
}

const PILLARS: PillarSpec[] = [
  {
    id: '01',
    tag: '01 · 状态机',
    title: 'gemtask + gemwatch',
    desc: 'macOS 4 路并发 · 3 秒监听唤醒',
    code: 'status.json → Webhook',
    tone: 'blue',
    accent: LIGHT_PALETTE.blueVivid,
    tint: LIGHT_PALETTE.blueSoft,
  },
  {
    id: '02',
    tag: '02 · 云盘接力',
    title: 'gemdrive Sync',
    desc: '代码打包上云 · 子代理并行回写',
    code: 'Drive + SHA-256 校验',
    tone: 'green',
    accent: LIGHT_PALETTE.greenVivid,
    tint: LIGHT_PALETTE.greenSoft,
  },
  {
    id: '03',
    tag: '03 · 本地沙盒',
    title: 'gemini-local-mcp',
    desc: '补齐 Win 本地目录 · 白名单命令',
    code: '--root Jail · 零依赖',
    tone: 'purple',
    accent: LIGHT_PALETTE.purpleVivid,
    tint: LIGHT_PALETTE.purpleSoft,
  },
];

export const ConceptScene: React.FC<{orientation: VideoOrientation}> = ({orientation}) => {
  const frame = useCurrentFrame(); // 0 .. 479 (16s = 4 beats * 4s)
  const {fps} = useVideoConfig();
  const m = getLayoutMetrics(orientation);

  const isBeat0 = frame < 120;

  // Optical zoom-through transition at end of Act I (448..479)
  const exitProgress = interpolate(frame, [448, 479], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const exitScale = interpolate(exitProgress, [0, 1], [1, 1.24]);
  const exitOpacity = interpolate(exitProgress, [0, 0.7, 1], [1, 0.55, 0]);
  const exitBlur = interpolate(exitProgress, [0, 1], [0, 12]);

  // Continuous gentle camera drift
  const camDrift = interpolate(frame, [0, 479], [0.985, 1.02]);

  // Beat 0 exit fade when transitioning to Architecture Bento at frame 120
  const beat0Opacity = interpolate(frame, [106, 120], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Bento enter at frame 118
  const bentoEnter = spring({
    frame: frame - 116,
    fps,
    config: {stiffness: 190, damping: 22, mass: 0.9},
  });

  const activePillarIdx = frame < 240 ? 0 : frame < 360 ? 1 : 2;
  const allHighlighted = frame >= 400;

  return (
    <AbsoluteFill
      style={{
        fontFamily: FONT_SANS,
        opacity: exitOpacity,
        transform: `scale(${camDrift * exitScale})`,
        filter: exitBlur > 0.1 ? `blur(${exitBlur.toFixed(1)}px)` : 'none',
        padding: `${m.padTop}px ${m.padX}px ${m.padBottom}px`,
        boxSizing: 'border-box',
      }}
    >
      {/* BEAT 1 (0s - 4s): Giant Headline + 3D Card Flip */}
      {isBeat0 && (
        <div
          style={{
            opacity: beat0Opacity,
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            alignItems: 'center',
            gap: m.isVertical ? 56 : 44,
          }}
        >
          <ElasticIn delay={0} style={{textAlign: 'center'}}>
            <SoftBadge
              text={frame < 52 ? 'WHY GEMINI-CARBON-KIT' : 'OPEN SOURCE · MIT · ZERO POPUP'}
              tone={frame < 52 ? 'coral' : 'blue'}
              fontSize={m.badgeSize}
            />
            <h1
              style={{
                margin: '22px 0 0',
                fontSize: m.heroTitleSize,
                fontWeight: 750,
                lineHeight: 1.13,
                letterSpacing: '-0.028em',
                color: LIGHT_PALETTE.inkPrimary,
              }}
            >
              {frame < 52 ? (
                <>
                  <span style={{color: LIGHT_PALETTE.inkMuted}}>算力充沛的 Gemini，</span>
                  <br />
                  却困在孤立聊天窗口？
                </>
              ) : (
                <>
                  把桌面 Gemini 变成
                  <br />
                  <span
                    style={{
                      background: 'linear-gradient(125deg, #1967D2 0%, #4285F4 52%, #7C3AED 100%)',
                      WebkitBackgroundClip: 'text',
                      WebkitTextFillColor: 'transparent',
                    }}
                  >
                    可编排的本地 Agent
                  </span>
                </>
              )}
            </h1>
          </ElasticIn>

          <ElasticIn delay={8} style={{width: '100%', display: 'flex', justifyContent: 'center'}}>
            <FlipCard3D
              flipFrame={46}
              width={m.isVertical ? '100%' : 1260}
              height={m.isVertical ? 580 : 380}
              radius={m.cardRadius}
              front={
                <div
                  style={{
                    height: '100%',
                    padding: m.isVertical ? '48px 44px' : '44px 56px',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    background:
                      'linear-gradient(145deg, #FFFFFF 0%, #FFF7F7 100%)',
                    boxSizing: 'border-box',
                  }}
                >
                  <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                    <SoftBadge text="BEFORE · 默认桌面端痛点" tone="coral" fontSize={m.badgeSize} />
                    <span
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: m.badgeSize,
                        fontWeight: 700,
                        color: LIGHT_PALETTE.coralInk,
                      }}
                    >
                      Manual GUI Only
                    </span>
                  </div>
                  <div
                    style={{
                      display: 'flex',
                      flexDirection: m.isVertical ? 'column' : 'row',
                      gap: 24,
                      fontSize: m.bodySize,
                      fontWeight: 650,
                      color: LIGHT_PALETTE.inkPrimary,
                    }}
                  >
                    <div
                      style={{
                        flex: 1,
                        backgroundColor: LIGHT_PALETTE.coralSoft,
                        borderRadius: 22,
                        padding: '22px 28px',
                      }}
                    >
                      ✕ 手动选目录盯窗口
                    </div>
                    <div
                      style={{
                        flex: 1,
                        backgroundColor: LIGHT_PALETTE.coralSoft,
                        borderRadius: 22,
                        padding: '22px 28px',
                      }}
                    >
                      ✕ 云端子代理摸不到本地盘
                    </div>
                    <div
                      style={{
                        flex: 1,
                        backgroundColor: LIGHT_PALETTE.coralSoft,
                        borderRadius: 22,
                        padding: '22px 28px',
                      }}
                    >
                      ✕ Win 版缺本地目录入口
                    </div>
                  </div>
                </div>
              }
              back={
                <div
                  style={{
                    height: '100%',
                    padding: m.isVertical ? '48px 44px' : '44px 56px',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    background:
                      'linear-gradient(145deg, #FFFFFF 0%, #F4F8FF 58%, #F3FBF7 100%)',
                    boxSizing: 'border-box',
                  }}
                >
                  <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                    <SoftBadge text="AFTER · gemini-carbon-kit" tone="green" fontSize={m.badgeSize} />
                    <span
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: m.badgeSize,
                        fontWeight: 700,
                        color: LIGHT_PALETTE.blueInk,
                      }}
                    >
                      Python 3.10+ · 零第三方依赖
                    </span>
                  </div>
                  <div
                    style={{
                      display: 'flex',
                      flexDirection: m.isVertical ? 'column' : 'row',
                      gap: 24,
                      fontSize: m.bodySize,
                      fontWeight: 700,
                      color: LIGHT_PALETTE.inkPrimary,
                    }}
                  >
                    <div
                      style={{
                        flex: 1,
                        backgroundColor: LIGHT_PALETTE.blueSoft,
                        borderRadius: 22,
                        padding: '22px 28px',
                        color: LIGHT_PALETTE.blueInk,
                      }}
                    >
                      ✓ 4 路并发 + 3s 唤醒
                    </div>
                    <div
                      style={{
                        flex: 1,
                        backgroundColor: LIGHT_PALETTE.greenSoft,
                        borderRadius: 22,
                        padding: '22px 28px',
                        color: LIGHT_PALETTE.greenInk,
                      }}
                    >
                      ✓ Drive 云盘接力校验
                    </div>
                    <div
                      style={{
                        flex: 1,
                        backgroundColor: LIGHT_PALETTE.purpleSoft,
                        borderRadius: 22,
                        padding: '22px 28px',
                        color: LIGHT_PALETTE.purpleInk,
                      }}
                    >
                      ✓ Win 根目录沙盒 MCP
                    </div>
                  </div>
                </div>
              }
            />
          </ElasticIn>
        </div>
      )}

      {/* BEATS 2-4 (4s - 16s): Progressive 3-Pillar Architecture Bento + Light Beams */}
      {!isBeat0 && (
        <div
          style={{
            opacity: bentoEnter,
            transform: `translateY(${interpolate(bentoEnter, [0, 1], [28, 0])}px)`,
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            gap: m.isVertical ? 28 : 24,
          }}
        >
          <div
            style={{
              display: 'flex',
              flexDirection: m.isVertical ? 'column' : 'row',
              justifyContent: 'space-between',
              alignItems: m.isVertical ? 'flex-start' : 'flex-end',
              gap: 20,
            }}
          >
            <div>
              <SoftBadge
                text={
                  allHighlighted
                    ? 'FULL ARCHITECTURE · 全景协同'
                    : `PILLAR 0${activePillarIdx + 1} · 核心模块演进`
                }
                tone={PILLARS[activePillarIdx].tone}
                fontSize={m.badgeSize}
              />
              <h2
                style={{
                  margin: '16px 0 0',
                  fontSize: m.sceneTitleSize,
                  fontWeight: 750,
                  letterSpacing: '-0.026em',
                  lineHeight: 1.12,
                  color: LIGHT_PALETTE.inkPrimary,
                }}
              >
                三大模块打通本地与云端
              </h2>
            </div>

            <div
              style={{
                backgroundColor: LIGHT_PALETTE.surfaceWhite,
                borderRadius: 24,
                padding: m.isVertical ? '20px 30px' : '18px 32px',
                boxShadow: SHADOWS.md,
                display: 'flex',
                alignItems: 'center',
                gap: 16,
              }}
            >
              <span
                style={{
                  width: 16,
                  height: 16,
                  borderRadius: '50%',
                  backgroundColor: LIGHT_PALETTE.blueVivid,
                  boxShadow: '0 0 0 6px rgba(66, 133, 244, 0.16)',
                }}
              />
              <span
                style={{
                  fontSize: m.bodySize,
                  fontWeight: 700,
                  color: LIGHT_PALETTE.inkPrimary,
                }}
              >
                Gemini Carbon · Task Mode
              </span>
            </div>
          </div>

          {!m.isVertical && (
            <svg
              width="1712"
              height="68"
              viewBox="0 0 1712 68"
              style={{alignSelf: 'center', overflow: 'visible'}}
            >
              <defs>
                <linearGradient id="archBusGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor={LIGHT_PALETTE.blueVivid} />
                  <stop offset="50%" stopColor={LIGHT_PALETTE.greenVivid} />
                  <stop offset="100%" stopColor={LIGHT_PALETTE.purpleVivid} />
                </linearGradient>
              </defs>
              <path
                d="M 856 0 L 856 30 M 270 30 L 1442 30 M 270 30 L 270 64 M 856 30 L 856 64 M 1442 30 L 1442 64"
                stroke="rgba(15, 23, 42, 0.10)"
                strokeWidth={3.5}
                fill="none"
                strokeLinecap="round"
              />
              <path
                d="M 270 30 L 1442 30"
                pathLength={1}
                stroke="url(#archBusGrad)"
                strokeWidth={5}
                fill="none"
                strokeLinecap="round"
                strokeDasharray="0.24 1.2"
                strokeDashoffset={1.1 - ((frame % 50) / 50) * 1.4}
              />
              {[270, 856, 1442].map((cx, i) => {
                const col = PILLARS[i].accent;
                const unlocked = frame >= 120 + i * 120;
                return (
                  <g key={cx} opacity={unlocked ? 1 : 0.25}>
                    <circle cx={cx} cy={62} r={14} fill={`${col}22`} />
                    <circle cx={cx} cy={62} r={7} fill={col} />
                  </g>
                );
              })}
            </svg>
          )}

          <div
            style={{
              flex: 1,
              display: 'flex',
              flexDirection: m.isVertical ? 'column' : 'row',
              gap: m.isVertical ? 24 : 30,
              alignItems: 'stretch',
            }}
          >
            {PILLARS.map((p, idx) => {
              const unlockFrame = 120 + idx * 120;
              const enter = spring({
                frame: frame - unlockFrame,
                fps,
                config: {stiffness: 210, damping: 20, mass: 0.85},
              });
              const isUnlocked = frame >= unlockFrame;
              const isCurrent = allHighlighted || activePillarIdx === idx;

              const scaleVal = isUnlocked
                ? interpolate(enter, [0, 1], [0.92, isCurrent ? 1.015 : 0.985])
                : 0.94;
              const opacityVal = isUnlocked ? interpolate(enter, [0, 1], [0.25, 1]) : 0.32;

              return (
                <div
                  key={p.id}
                  style={{
                    flex: 1,
                    opacity: opacityVal,
                    transform: `translateY(${isUnlocked ? interpolate(enter, [0, 1], [24, 0]) : 16}px) scale(${scaleVal})`,
                    backgroundColor: LIGHT_PALETTE.surfaceWhite,
                    borderRadius: m.cardRadius,
                    boxShadow: isCurrent
                      ? `${SHADOWS.hero}, 0 0 0 2.5px ${p.accent}55`
                      : SHADOWS.md,
                    padding: m.isVertical ? '32px 38px' : '36px 36px',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    boxSizing: 'border-box',
                  }}
                >
                  <div>
                    <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                      <SoftBadge text={p.tag} tone={p.tone} fontSize={m.badgeSize} />
                      <span
                        style={{
                          fontFamily: FONT_MONO,
                          fontSize: m.badgeSize,
                          fontWeight: 750,
                          color: p.accent,
                        }}
                      >
                        {isUnlocked ? 'ACTIVE' : 'QUEUED'}
                      </span>
                    </div>
                    <div
                      style={{
                        marginTop: m.isVertical ? 16 : 22,
                        fontSize: m.cardTitleSize,
                        fontWeight: 750,
                        letterSpacing: '-0.02em',
                        color: LIGHT_PALETTE.inkPrimary,
                        lineHeight: 1.16,
                      }}
                    >
                      {p.title}
                    </div>
                    <div
                      style={{
                        marginTop: 12,
                        fontSize: m.bodySize,
                        fontWeight: 550,
                        color: LIGHT_PALETTE.inkSecondary,
                        lineHeight: 1.35,
                      }}
                    >
                      {p.desc}
                    </div>
                  </div>

                  <div
                    style={{
                      marginTop: m.isVertical ? 18 : 26,
                      backgroundColor: p.tint,
                      borderRadius: 18,
                      padding: '16px 22px',
                      fontFamily: FONT_MONO,
                      fontSize: m.codeSize,
                      fontWeight: 650,
                      color:
                        p.tone === 'blue'
                          ? LIGHT_PALETTE.blueInk
                          : p.tone === 'green'
                          ? LIGHT_PALETTE.greenInk
                          : LIGHT_PALETTE.purpleInk,
                    }}
                  >
                    {p.code}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
