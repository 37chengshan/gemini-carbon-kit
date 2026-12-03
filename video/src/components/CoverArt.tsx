import React from 'react';
import {AbsoluteFill} from 'remotion';
import {FONT_MONO, FONT_SANS, LIGHT_PALETTE, SHADOWS} from '../theme';
import {SoftBadge} from './MotionPrimitives';

export type CoverRatio = '16:9' | '9:16' | '3:4';

const TactileWorkflowPrCard: React.FC<{
  compact?: boolean;
  tilt?: boolean;
}> = ({compact = false, tilt = false}) => {
  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        transform: tilt ? 'perspective(1500px) rotateX(4deg) rotateY(-7deg)' : 'none',
      }}
    >
      {/* Soft emerald/blue ambient aura behind card */}
      <div
        style={{
          position: 'absolute',
          inset: '16px 28px -18px',
          borderRadius: 36,
          background:
            'radial-gradient(circle at 30% 30%, rgba(66,133,244,0.18), transparent 65%), radial-gradient(circle at 78% 75%, rgba(52,168,83,0.22), transparent 65%)',
          filter: 'blur(28px)',
        }}
      />

      {/* Layered 2.5D backplate card */}
      <div
        style={{
          position: 'absolute',
          left: 28,
          right: 28,
          bottom: -18,
          height: 90,
          borderRadius: 30,
          backgroundColor: 'rgba(255, 255, 255, 0.68)',
          boxShadow: SHADOWS.sm,
        }}
      />

      {/* Primary Pure-White Porcelain Card */}
      <div
        style={{
          position: 'relative',
          backgroundColor: LIGHT_PALETTE.surfaceWhite,
          borderRadius: 34,
          boxShadow: SHADOWS.hero,
          padding: compact ? '38px 42px' : '44px 48px',
          display: 'flex',
          flexDirection: 'column',
          gap: compact ? 26 : 30,
          boxSizing: 'border-box',
        }}
      >
        {/* Top Green Checkmark PR Banner */}
        <div style={{display: 'flex', alignItems: 'center', gap: 22}}>
          <div
            style={{
              width: 78,
              height: 78,
              borderRadius: 22,
              background: 'linear-gradient(135deg, #34A853 0%, #16A34A 100%)',
              boxShadow: '0 14px 28px -6px rgba(22, 163, 74, 0.45)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0,
            }}
          >
            <svg width={44} height={44} viewBox="0 0 28 28">
              <path
                d="M 5.5 14.5 L 11.5 20.5 L 22.5 8.5"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth={3.8}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </div>
          <div>
            <div
              style={{
                fontFamily: FONT_MONO,
                fontSize: 26,
                fontWeight: 700,
                color: LIGHT_PALETTE.greenInk,
                backgroundColor: LIGHT_PALETTE.greenSoft,
                display: 'inline-block',
                padding: '6px 18px',
                borderRadius: 999,
              }}
            >
              PR #128 · 14/14 CHECKS GREEN
            </div>
            <div
              style={{
                marginTop: 8,
                fontSize: compact ? 38 : 42,
                fontWeight: 750,
                letterSpacing: '-0.02em',
                color: LIGHT_PALETTE.inkPrimary,
              }}
            >
              自动派活 → 3s 唤醒 → 交 PR
            </div>
          </div>
        </div>

        <div
          style={{
            height: 6,
            borderRadius: 99,
            background: 'linear-gradient(90deg, #4285F4 0%, #34A853 52%, #8B5CF6 100%)',
          }}
        />

        <div style={{display: 'flex', flexDirection: 'column', gap: 16}}>
          {[
            {
              tag: '01',
              title: 'macOS 4 路并发 + 3 秒状态唤醒',
              sub: 'gemtask · status.json',
              bg: LIGHT_PALETTE.blueSoft,
              col: LIGHT_PALETTE.blueInk,
            },
            {
              tag: '02',
              title: 'Google Drive 云端子代理接力',
              sub: 'gemdrive · SHA-256',
              bg: LIGHT_PALETTE.greenSoft,
              col: LIGHT_PALETTE.greenInk,
            },
            {
              tag: '03',
              title: 'Windows 根目录沙盒 MCP',
              sub: '--root Jail · 零依赖',
              bg: LIGHT_PALETTE.purpleSoft,
              col: LIGHT_PALETTE.purpleInk,
            },
          ].map((item) => (
            <div
              key={item.tag}
              style={{
                backgroundColor: item.bg,
                borderRadius: 20,
                padding: compact ? '18px 24px' : '20px 26px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: 16,
              }}
            >
              <div style={{display: 'flex', alignItems: 'center', gap: 14}}>
                <span
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 26,
                    fontWeight: 800,
                    color: item.col,
                  }}
                >
                  {item.tag}
                </span>
                <span
                  style={{
                    fontSize: compact ? 30 : 32,
                    fontWeight: 700,
                    color: LIGHT_PALETTE.inkPrimary,
                  }}
                >
                  {item.title}
                </span>
              </div>
              <span
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 24,
                  fontWeight: 650,
                  color: item.col,
                }}
              >
                {item.sub}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export const CoverArt: React.FC<{ratio: CoverRatio}> = ({ratio}) => {
  const isLandscape = ratio === '16:9';
  const isVertical = ratio === '9:16';

  return (
    <AbsoluteFill
      style={{
        backgroundColor: LIGHT_PALETTE.canvasCool,
        backgroundImage: [
          'radial-gradient(ellipse 55% 50% at 18% 18%, rgba(66, 133, 244, 0.13) 0%, rgba(66, 133, 244, 0.04) 48%, transparent 80%)',
          'radial-gradient(ellipse 52% 48% at 84% 78%, rgba(52, 168, 83, 0.12) 0%, rgba(52, 168, 83, 0.04) 48%, transparent 80%)',
          'radial-gradient(ellipse 44% 40% at 75% 18%, rgba(139, 92, 246, 0.10) 0%, transparent 72%)',
        ].join(', '),
        color: LIGHT_PALETTE.inkPrimary,
        fontFamily: FONT_SANS,
        overflow: 'hidden',
        boxSizing: 'border-box',
      }}
    >
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(to right, rgba(15, 23, 42, 0.038) 1px, transparent 1px), linear-gradient(to bottom, rgba(15, 23, 42, 0.038) 1px, transparent 1px)',
          backgroundSize: '56px 56px',
          WebkitMaskImage:
            'radial-gradient(ellipse 80% 75% at 50% 48%, black 42%, transparent 92%)',
          maskImage:
            'radial-gradient(ellipse 80% 75% at 50% 48%, black 42%, transparent 92%)',
          pointerEvents: 'none',
        }}
      />

      {/* 16:9 Landscape Layout (1920x1080) */}
      {isLandscape && (
        <div
          style={{
            position: 'absolute',
            inset: '88px 108px 104px',
            display: 'flex',
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 68,
          }}
        >
          <div style={{flex: '0 0 840px', display: 'flex', flexDirection: 'column', gap: 28}}>
            <div style={{display: 'flex', alignItems: 'center', gap: 16}}>
              <SoftBadge text="OPEN SOURCE · MIT" tone="blue" fontSize={26} />
              <SoftBadge text="零弹窗闭环" tone="green" fontSize={26} />
            </div>

            <div
              style={{
                fontFamily: FONT_MONO,
                fontSize: 34,
                fontWeight: 750,
                color: LIGHT_PALETTE.blueInk,
              }}
            >
              gemini-carbon-kit
            </div>

            <h1
              style={{
                margin: 0,
                fontSize: 106,
                fontWeight: 800,
                lineHeight: 1.11,
                letterSpacing: '-0.03em',
                color: LIGHT_PALETTE.inkPrimary,
              }}
            >
              把 Gemini App
              <br />
              变成
              <span
                style={{
                  background: 'linear-gradient(125deg, #1967D2 0%, #4285F4 52%, #7C3AED 100%)',
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                }}
              >
                本地 Agent
              </span>
            </h1>

            <div
              style={{
                fontSize: 42,
                fontWeight: 600,
                color: LIGHT_PALETTE.inkSecondary,
                lineHeight: 1.38,
              }}
            >
              4 路并发 · 3 秒唤醒 · 云盘接力 · Win MCP
            </div>
          </div>

          <div style={{flex: 1}}>
            <TactileWorkflowPrCard tilt />
          </div>
        </div>
      )}

      {/* 9:16 Vertical Layout (1080x1920): Safe Stage y: 240..1580 */}
      {isVertical && (
        <div
          style={{
            position: 'absolute',
            top: 240,
            bottom: 310,
            left: 72,
            right: 72,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            alignItems: 'center',
            textAlign: 'center',
          }}
        >
          <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 22}}>
            <div style={{display: 'flex', gap: 14}}>
              <SoftBadge text="OPEN SOURCE · MIT" tone="blue" fontSize={28} />
              <SoftBadge text="零弹窗 Agent" tone="green" fontSize={28} />
            </div>

            <h1
              style={{
                margin: '6px 0 0',
                fontSize: 98,
                fontWeight: 800,
                lineHeight: 1.12,
                letterSpacing: '-0.03em',
                color: LIGHT_PALETTE.inkPrimary,
              }}
            >
              把 Gemini App
              <br />
              变成可编排的
              <br />
              <span
                style={{
                  background: 'linear-gradient(125deg, #1967D2 0%, #4285F4 52%, #7C3AED 100%)',
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                }}
              >
                本地 Agent
              </span>
            </h1>
          </div>

          <TactileWorkflowPrCard compact />

          <div
            style={{
              fontFamily: FONT_MONO,
              fontSize: 30,
              fontWeight: 700,
              color: LIGHT_PALETTE.inkMuted,
            }}
          >
            gemini-carbon-kit · Python 零外部依赖
          </div>
        </div>
      )}

      {/* 3:4 Feed Cover Layout (1080x1440) */}
      {!isLandscape && !isVertical && (
        <div
          style={{
            position: 'absolute',
            inset: '82px 68px 96px',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
          }}
        >
          <div style={{display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 20}}>
            <div style={{display: 'flex', gap: 14}}>
              <SoftBadge text="OPEN SOURCE · MIT" tone="blue" fontSize={26} />
              <SoftBadge text="Python 零依赖" tone="purple" fontSize={26} />
            </div>

            <h1
              style={{
                margin: '4px 0 0',
                fontSize: 100,
                fontWeight: 800,
                lineHeight: 1.11,
                letterSpacing: '-0.03em',
                color: LIGHT_PALETTE.inkPrimary,
              }}
            >
              把 Gemini 变成
              <br />
              <span
                style={{
                  background: 'linear-gradient(125deg, #1967D2 0%, #4285F4 52%, #7C3AED 100%)',
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                }}
              >
                自动干活的 Agent
              </span>
            </h1>

            <div
              style={{
                fontSize: 38,
                fontWeight: 650,
                color: LIGHT_PALETTE.inkSecondary,
              }}
            >
              零弹窗 4 路并发 · 3 秒唤醒 · 云盘协同 · Win MCP
            </div>
          </div>

          <TactileWorkflowPrCard compact />
        </div>
      )}
    </AbsoluteFill>
  );
};
