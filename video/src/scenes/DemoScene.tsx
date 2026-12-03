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
import {
  CountdownRing3s,
  ElasticIn,
  PrMergedHeroCard,
  SoftBadge,
  StatusJsonTypewriter,
  WebhookBeamLink,
} from '../components/MotionPrimitives';

const STEPS = [
  {num: '01', zh: '零弹窗派活', tone: 'blue' as const},
  {num: '02', zh: 'status.json', tone: 'blue' as const},
  {num: '03', zh: '3 秒唤醒', tone: 'green' as const},
  {num: '04', zh: '自动 PR 闭环', tone: 'purple' as const},
];

export const DemoScene: React.FC<{orientation: VideoOrientation}> = ({orientation}) => {
  const frame = useCurrentFrame(); // 0 .. 959 (32s total: 4 chapters * 8s, subdivided into 3-4s beats)
  const {fps} = useVideoConfig();
  const m = getLayoutMetrics(orientation);

  const stageIndex = Math.min(Math.floor(frame / 240), 3);
  const stageFrame = frame - stageIndex * 240;

  // Finale hero card on last 66 frames (00:45.8 - 00:48.0)
  const isFinale = frame >= 894;
  const finaleProgress = spring({
    frame: frame - 894,
    fps,
    config: {stiffness: 200, damping: 22, mass: 0.85},
  });

  const isSecondSubBeat = stageFrame >= 115;
  const subBeatSpring = spring({
    frame: stageFrame - 115,
    fps,
    config: {stiffness: 210, damping: 20, mass: 0.85},
  });

  const stageDrift = interpolate(stageFrame, [0, 239], [0.99, 1.018], {
    extrapolateRight: 'clamp',
  });

  const cliCmd = `$ gemtask start --folder ~/payment-api --id fix-42`;
  const typedLen = Math.floor(
    interpolate(stageFrame, [8, 56], [0, cliCmd.length], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    })
  );

  return (
    <AbsoluteFill
      style={{
        fontFamily: FONT_SANS,
        padding: `${m.padTop}px ${m.padX}px ${m.padBottom}px`,
        boxSizing: 'border-box',
        transform: `scale(${stageDrift})`,
      }}
    >
      {isFinale ? (
        <div
          style={{
            flex: 1,
            opacity: finaleProgress,
            transform: `translateY(${interpolate(finaleProgress, [0, 1], [32, 0])}px) scale(${interpolate(
              finaleProgress,
              [0, 1],
              [0.95, 1]
            )})`,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            textAlign: 'center',
            gap: 32,
          }}
        >
          <SoftBadge text="MIT LICENSE · ZERO EXTERNAL DEPS" tone="green" fontSize={m.badgeSize} />
          <h1
            style={{
              margin: 0,
              fontSize: m.isVertical ? 94 : 104,
              fontWeight: 800,
              letterSpacing: '-0.03em',
              lineHeight: 1.1,
              color: LIGHT_PALETTE.inkPrimary,
            }}
          >
            gemini-carbon-kit
          </h1>
          <div
            style={{
              fontSize: m.bodySize,
              fontWeight: 600,
              color: LIGHT_PALETTE.inkSecondary,
              maxWidth: m.isVertical ? 880 : 1280,
              lineHeight: 1.4,
            }}
          >
            把桌面版 Gemini App 变成零弹窗、可排队、自动交 PR 的本地 Agent
          </div>
          <div
            style={{
              marginTop: 12,
              display: 'flex',
              flexDirection: m.isVertical ? 'column' : 'row',
              gap: 20,
            }}
          >
            <SoftBadge text="macOS gemtask + gemwatch" tone="blue" fontSize={m.badgeSize} />
            <SoftBadge text="Google Drive 子代理同步" tone="green" fontSize={m.badgeSize} />
            <SoftBadge text="Windows 根目录 MCP" tone="purple" fontSize={m.badgeSize} />
          </div>
        </div>
      ) : (
        <div
          style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            gap: m.isVertical ? 30 : 26,
          }}
        >
          {/* Compact Tactile Stepper Pills + Giant >=88px Stage Headline */}
          <div>
            <div
              style={{
                display: 'flex',
                gap: m.isVertical ? 14 : 18,
                marginBottom: m.isVertical ? 24 : 20,
                flexWrap: 'wrap',
              }}
            >
              {STEPS.map((st, idx) => {
                const active = idx === stageIndex;
                const done = idx < stageIndex;
                return (
                  <div
                    key={st.num}
                    style={{
                      padding: m.isVertical ? '12px 22px' : '10px 24px',
                      borderRadius: 999,
                      backgroundColor: active
                        ? LIGHT_PALETTE.surfaceWhite
                        : done
                        ? LIGHT_PALETTE.greenSoft
                        : 'rgba(15, 23, 42, 0.04)',
                      boxShadow: active ? SHADOWS.pill : 'none',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 10,
                      fontSize: m.badgeSize,
                      fontWeight: active ? 750 : 600,
                      color: active
                        ? LIGHT_PALETTE.blueInk
                        : done
                        ? LIGHT_PALETTE.greenInk
                        : LIGHT_PALETTE.inkMuted,
                    }}
                  >
                    <span style={{fontFamily: FONT_MONO}}>{done ? '✓' : st.num}</span>
                    <span>{st.zh}</span>
                  </div>
                );
              })}
            </div>

            <ElasticIn key={`title-${stageIndex}-${isSecondSubBeat ? 'b' : 'a'}`} delay={0}>
              <h2
                style={{
                  margin: 0,
                  fontSize: m.sceneTitleSize,
                  fontWeight: 750,
                  letterSpacing: '-0.026em',
                  lineHeight: 1.13,
                  color: LIGHT_PALETTE.inkPrimary,
                }}
              >
                {stageIndex === 0 &&
                  (!isSecondSubBeat ? '一行命令零弹窗派活' : '4 路并发槽位自动挂载')}
                {stageIndex === 1 &&
                  (!isSecondSubBeat ? '实时打字更新 status.json' : '双文件落盘 · STATUS: DONE')}
                {stageIndex === 2 &&
                  (!isSecondSubBeat ? 'gemwatch 3 秒倒计时轮询' : 'Webhook 光束秒级唤醒编排器')}
                {stageIndex === 3 &&
                  (stageFrame < 105 ? '自动验收并点亮绿色 PR' : '释放槽位 · 无缝接力下一单')}
              </h2>
            </ElasticIn>
          </div>

          {/* STAGE 0 (16s - 24s) */}
          {stageIndex === 0 && (
            <div
              style={{
                flex: 1,
                display: 'flex',
                flexDirection: m.isVertical ? 'column' : 'row',
                gap: 30,
                alignItems: 'stretch',
              }}
            >
              <ElasticIn
                delay={4}
                style={{
                  flex: m.isVertical ? undefined : 1.12,
                  backgroundColor: LIGHT_PALETTE.surfaceWhite,
                  borderRadius: m.cardRadius,
                  boxShadow: SHADOWS.hero,
                  padding: m.isVertical ? '36px 40px' : '38px 44px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                }}
              >
                <div>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      marginBottom: 24,
                    }}
                  >
                    <SoftBadge text="ORCHESTRATOR CLI" tone="blue" fontSize={m.badgeSize} />
                    <span
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: m.badgeSize,
                        color: LIGHT_PALETTE.inkMuted,
                      }}
                    >
                      macOS AX Driver
                    </span>
                  </div>
                  <div
                    style={{
                      backgroundColor: LIGHT_PALETTE.surfaceSunken,
                      borderRadius: 22,
                      padding: '26px 30px',
                      fontFamily: FONT_MONO,
                      fontSize: m.codeSize,
                      fontWeight: 650,
                      color: LIGHT_PALETTE.inkPrimary,
                      lineHeight: 1.45,
                    }}
                  >
                    <span style={{color: LIGHT_PALETTE.blueVivid}}>❯ </span>
                    {cliCmd.slice(2, Math.max(2, typedLen))}
                    {stageFrame < 58 && <span style={{color: LIGHT_PALETTE.blueVivid}}>▋</span>}
                  </div>
                </div>

                {stageFrame >= 58 && (
                  <ElasticIn
                    delay={0}
                    style={{
                      marginTop: 24,
                      backgroundColor: LIGHT_PALETTE.greenSoft,
                      borderRadius: 22,
                      padding: '22px 28px',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      fontSize: m.bodySize,
                      fontWeight: 700,
                      color: LIGHT_PALETTE.greenInk,
                    }}
                  >
                    <span>✓ 目录复用 kept · 契约已注入</span>
                    <span style={{fontFamily: FONT_MONO}}>0 弹窗</span>
                  </ElasticIn>
                )}
              </ElasticIn>

              <div
                style={{
                  flex: m.isVertical ? 1 : 0.88,
                  backgroundColor: LIGHT_PALETTE.surfaceWhite,
                  borderRadius: m.cardRadius,
                  boxShadow: isSecondSubBeat
                    ? `${SHADOWS.hero}, 0 0 0 2.5px rgba(66,133,244,0.35)`
                    : SHADOWS.md,
                  padding: m.isVertical ? '36px 40px' : '38px 42px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  transform: `scale(${isSecondSubBeat ? interpolate(subBeatSpring, [0, 0.5, 1], [1, 1.03, 1.01]) : 0.98})`,
                }}
              >
                <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                  <SoftBadge text="CARBON TASK SLOTS" tone="purple" fontSize={m.badgeSize} />
                  <span
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: m.badgeSize,
                      fontWeight: 700,
                      color: LIGHT_PALETTE.blueInk,
                    }}
                  >
                    4 路并发池
                  </span>
                </div>

                <div style={{display: 'flex', flexDirection: 'column', gap: 18, marginTop: 20}}>
                  {[
                    {slot: 'Slot 01', task: 'fix-42 · Retry 幂等锁', state: 'Running', active: true},
                    {slot: 'Slot 02', task: 'tests-09 · 解析器单测', state: 'Running', active: isSecondSubBeat},
                    {slot: 'Slot 03', task: 'docs-04 · 协议文档', state: isSecondSubBeat ? 'Queued' : 'Idle', active: false},
                  ].map((row) => (
                    <div
                      key={row.slot}
                      style={{
                        padding: '20px 26px',
                        borderRadius: 20,
                        backgroundColor: row.active
                          ? LIGHT_PALETTE.blueSoft
                          : LIGHT_PALETTE.surfaceSunken,
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        fontSize: m.bodySize,
                        fontWeight: 650,
                        color: LIGHT_PALETTE.inkPrimary,
                      }}
                    >
                      <span>{row.task}</span>
                      <span
                        style={{
                          fontFamily: FONT_MONO,
                          fontSize: Math.max(32, m.badgeSize),
                          color: row.active ? LIGHT_PALETTE.blueInk : LIGHT_PALETTE.inkMuted,
                          fontWeight: 700,
                        }}
                      >
                        {row.state}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* STAGE 1 (24s - 32s) */}
          {stageIndex === 1 && (
            <div
              style={{
                flex: 1,
                display: 'flex',
                flexDirection: m.isVertical ? 'column' : 'row',
                gap: 30,
                alignItems: 'stretch',
              }}
            >
              <StatusJsonTypewriter
                localFrame={stageFrame}
                switchToDoneFrame={115}
                codeFontSize={m.codeSize}
                badgeFontSize={m.badgeSize}
              />

              <div
                style={{
                  flex: 0.92,
                  backgroundColor: LIGHT_PALETTE.surfaceWhite,
                  borderRadius: 30,
                  boxShadow: isSecondSubBeat
                    ? `${SHADOWS.hero}, 0 0 0 2.5px rgba(52,168,83,0.38)`
                    : SHADOWS.md,
                  padding: m.isVertical ? '36px 40px' : '36px 42px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  opacity: isSecondSubBeat ? 1 : 0.78,
                  transform: `scale(${isSecondSubBeat ? interpolate(subBeatSpring, [0, 0.5, 1], [0.97, 1.03, 1]) : 0.97})`,
                }}
              >
                <div>
                  <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
                    <span
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: m.badgeSize,
                        fontWeight: 700,
                        color: LIGHT_PALETTE.purpleInk,
                      }}
                    >
                      .gemini-tasks/fix-42.md
                    </span>
                    <SoftBadge
                      text={isSecondSubBeat ? 'REPORT READY' : 'WRITING...'}
                      tone={isSecondSubBeat ? 'green' : 'purple'}
                      fontSize={m.badgeSize}
                    />
                  </div>

                  <div
                    style={{
                      marginTop: 24,
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 16,
                      fontSize: m.bodySize,
                      fontWeight: 600,
                      color: LIGHT_PALETTE.inkSecondary,
                      lineHeight: 1.4,
                    }}
                  >
                    <div>• 新增 retry.py 幂等锁校验</div>
                    <div>• 离线单测：14 / 14 全部通过</div>
                    <div>• 联网推分支交由编排器执行</div>
                  </div>
                </div>

                {isSecondSubBeat && (
                  <ElasticIn
                    delay={0}
                    style={{
                      marginTop: 22,
                      background: 'linear-gradient(135deg, #34A853 0%, #16A34A 100%)',
                      color: '#FFFFFF',
                      borderRadius: 22,
                      padding: '20px 30px',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      fontFamily: FONT_MONO,
                      fontSize: m.bodySize,
                      fontWeight: 800,
                      boxShadow: '0 14px 30px -8px rgba(22, 163, 74, 0.45)',
                    }}
                  >
                    <span>STATUS: DONE</span>
                    <span>✓ 契约闭环</span>
                  </ElasticIn>
                )}
              </div>
            </div>
          )}

          {/* STAGE 2 (32s - 40s) */}
          {stageIndex === 2 && (
            <div
              style={{
                flex: 1,
                backgroundColor: LIGHT_PALETTE.surfaceWhite,
                borderRadius: m.cardRadius,
                boxShadow: SHADOWS.hero,
                padding: m.isVertical ? '44px 40px' : '44px 56px',
                display: 'flex',
                flexDirection: m.isVertical ? 'column' : 'row',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: m.isVertical ? 28 : 32,
              }}
            >
              <CountdownRing3s localFrame={stageFrame} size={m.isVertical ? 320 : 290} />

              <WebhookBeamLink localFrame={Math.max(0, stageFrame - 90)} isVertical={m.isVertical} />

              <div
                style={{
                  flex: 1,
                  width: m.isVertical ? '100%' : undefined,
                  backgroundColor:
                    stageFrame >= 95 ? LIGHT_PALETTE.greenSoft : LIGHT_PALETTE.surfaceSunken,
                  borderRadius: 28,
                  padding: m.isVertical ? '34px 38px' : '36px 40px',
                  boxShadow:
                    stageFrame >= 95 ? '0 0 0 2px rgba(52, 168, 83, 0.35)' : 'none',
                  boxSizing: 'border-box',
                }}
              >
                <SoftBadge
                  text={stageFrame >= 95 ? 'WEBHOOK DELIVERED · 2.4s' : 'LISTENING · 3.0s LOOP'}
                  tone={stageFrame >= 95 ? 'green' : 'blue'}
                  fontSize={m.badgeSize}
                />
                <div
                  style={{
                    marginTop: 20,
                    fontSize: m.cardTitleSize,
                    fontWeight: 750,
                    color: LIGHT_PALETTE.inkPrimary,
                    lineHeight: 1.2,
                  }}
                >
                  {stageFrame >= 95 ? 'Orca 编排器已秒级唤醒' : '等待状态文件变更...'}
                </div>
                <div
                  style={{
                    marginTop: 14,
                    fontFamily: FONT_MONO,
                    fontSize: m.codeSize,
                    fontWeight: 650,
                    color: stageFrame >= 95 ? LIGHT_PALETTE.greenInk : LIGHT_PALETTE.inkSecondary,
                  }}
                >
                  event: &quot;task.finished&quot; · id: &quot;fix-42&quot;
                </div>
              </div>
            </div>
          )}

          {/* STAGE 3 (40s - 45.8s) */}
          {stageIndex === 3 && (
            <div
              style={{
                flex: 1,
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'center',
                gap: 28,
              }}
            >
              <PrMergedHeroCard
                localFrame={stageFrame}
                switchFrame={34}
                titleSize={m.cardTitleSize}
                bodySize={m.bodySize}
                badgeSize={m.badgeSize}
              />
            </div>
          )}
        </div>
      )}
    </AbsoluteFill>
  );
};
