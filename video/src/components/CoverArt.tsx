import React from 'react';
import {AbsoluteFill} from 'remotion';

export type CoverRatio = '16:9' | '9:16' | '3:4';

const FONT_STACK =
  '"Inter", "SF Pro Display", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif';
const MONO = '"JetBrains Mono", "SF Mono", Consolas, monospace';

export const CoverArt: React.FC<{ratio: CoverRatio}> = ({ratio}) => {
  const isLandscape = ratio === '16:9';
  const isVertical = ratio === '9:16';

  const pillars = [
    {tag: '01 · STATE MACHINE', name: '3s Webhook Loop', desc: 'gemtask + status.json', color: '#38BDF8'},
    {tag: '02 · CLOUD RELAY', name: 'Google Drive Sync', desc: 'Drive/gemini-dev/<proj>', color: '#34D399'},
    {tag: '03 · WINDOWS MCP', name: 'Root-Jailed Tools', desc: '--root + Allowlist CLI', color: '#A78BFA'},
  ];

  return (
    <AbsoluteFill
      style={{
        backgroundColor: '#060A14',
        backgroundImage:
          'radial-gradient(circle at 18% 18%, rgba(56, 189, 248, 0.22), transparent 48%), radial-gradient(circle at 85% 82%, rgba(16, 185, 129, 0.18), transparent 48%)',
        color: '#F8FAFC',
        fontFamily: FONT_STACK,
        padding: isLandscape ? '76px 96px' : isVertical ? '150px 72px' : '96px 72px',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        boxSizing: 'border-box',
      }}
    >
      {/* Engineering Grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(rgba(148, 163, 184, 0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(148, 163, 184, 0.06) 1px, transparent 1px)',
          backgroundSize: '56px 56px',
          pointerEvents: 'none',
        }}
      />

      {/* Top Badge Row */}
      <div style={{display: 'flex', alignItems: 'center', gap: 16, zIndex: 2}}>
        <span
          style={{
            padding: '10px 22px',
            borderRadius: 999,
            backgroundColor: 'rgba(56, 189, 248, 0.16)',
            border: '1.5px solid rgba(56, 189, 248, 0.55)',
            color: '#7DD3FC',
            fontSize: isLandscape ? 22 : 24,
            fontWeight: 800,
            letterSpacing: 1.5,
          }}
        >
          OPEN SOURCE · MIT
        </span>
        <span
          style={{
            padding: '10px 22px',
            borderRadius: 999,
            backgroundColor: 'rgba(16, 185, 129, 0.14)',
            border: '1.5px solid rgba(16, 185, 129, 0.45)',
            color: '#6EE7B7',
            fontSize: isLandscape ? 22 : 24,
            fontWeight: 700,
          }}
        >
          ZERO-POPUP WORKFLOW
        </span>
      </div>

      {/* Main Hero Typography */}
      <div style={{zIndex: 2, marginTop: isLandscape ? 10 : 24}}>
        <div
          style={{
            fontFamily: MONO,
            fontSize: isLandscape ? 32 : 34,
            fontWeight: 700,
            color: '#38BDF8',
            marginBottom: 18,
          }}
        >
          gemini-carbon-kit
        </div>
        <div
          style={{
            fontSize: isLandscape ? 82 : isVertical ? 84 : 76,
            fontWeight: 900,
            lineHeight: 1.12,
            letterSpacing: -1.5,
            color: '#FFFFFF',
          }}
        >
          把 Gemini App 变成
          <br />
          <span style={{color: '#38BDF8'}}>可编排的本地 Agent</span>
        </div>
        <div
          style={{
            marginTop: 24,
            fontSize: isLandscape ? 32 : 34,
            fontWeight: 500,
            color: '#CBD5E1',
            lineHeight: 1.4,
          }}
        >
          4 路并发派活 · 3 秒状态唤醒 · 云盘子代理接力 · Windows 本地 MCP
        </div>
      </div>

      {/* Three Architecture Pillars */}
      <div
        style={{
          zIndex: 2,
          display: 'flex',
          flexDirection: isLandscape ? 'row' : 'column',
          gap: 24,
        }}
      >
        {pillars.map((p) => (
          <div
            key={p.tag}
            style={{
              flex: 1,
              backgroundColor: 'rgba(15, 23, 42, 0.92)',
              border: `2px solid ${p.color}`,
              borderRadius: 22,
              padding: isLandscape ? '26px 28px' : '28px 32px',
              boxShadow: `0 16px 36px rgba(0,0,0,0.45)`,
            }}
          >
            <div style={{fontSize: 18, fontWeight: 800, color: p.color, letterSpacing: 1.4}}>
              {p.tag}
            </div>
            <div style={{fontSize: 32, fontWeight: 800, marginTop: 8, color: '#F8FAFC'}}>
              {p.name}
            </div>
            <div
              style={{
                fontFamily: MONO,
                fontSize: 20,
                color: '#94A3B8',
                marginTop: 8,
              }}
            >
              {p.desc}
            </div>
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};
