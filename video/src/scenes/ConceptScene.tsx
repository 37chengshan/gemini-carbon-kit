import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {VideoOrientation} from '../Video';

interface NodeCardProps {
  badge: string;
  title: string;
  subtitle: string;
  detail: string;
  accent: string;
  progress: number;
  isVertical: boolean;
}

const NodeCard: React.FC<NodeCardProps> = ({
  badge,
  title,
  subtitle,
  detail,
  accent,
  progress,
  isVertical,
}) => {
  return (
    <div
      style={{
        opacity: progress,
        transform: `translateY(${interpolate(progress, [0, 1], [32, 0])}px) scale(${interpolate(
          progress,
          [0, 1],
          [0.94, 1]
        )})`,
        backgroundColor: 'rgba(15, 23, 42, 0.88)',
        border: `1.5px solid ${accent}`,
        borderRadius: 22,
        padding: isVertical ? '24px 28px' : '26px 28px',
        boxShadow: `0 18px 42px rgba(0, 0, 0, 0.45), 0 0 28px ${accent}22`,
        display: 'flex',
        flexDirection: 'column',
        gap: 10,
        width: isVertical ? '100%' : 480,
        boxSizing: 'border-box',
      }}
    >
      <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}>
        <span
          style={{
            fontSize: isVertical ? 19 : 16,
            fontWeight: 700,
            letterSpacing: 1.4,
            color: accent,
            textTransform: 'uppercase',
          }}
        >
          {badge}
        </span>
        <div
          style={{
            width: 10,
            height: 10,
            borderRadius: '50%',
            backgroundColor: accent,
            boxShadow: `0 0 12px ${accent}`,
          }}
        />
      </div>
      <div style={{fontSize: isVertical ? 32 : 28, fontWeight: 800, color: '#F8FAFC'}}>
        {title}
      </div>
      <div style={{fontSize: isVertical ? 23 : 19, fontWeight: 600, color: '#CBD5E1'}}>
        {subtitle}
      </div>
      <div
        style={{
          marginTop: 4,
          fontFamily: '"JetBrains Mono", "SF Mono", Consolas, monospace',
          fontSize: isVertical ? 19 : 16,
          color: '#94A3B8',
          backgroundColor: 'rgba(2, 6, 23, 0.72)',
          padding: '10px 14px',
          borderRadius: 12,
          border: '1px solid rgba(148, 163, 184, 0.16)',
        }}
      >
        {detail}
      </div>
    </div>
  );
};

export const ConceptScene: React.FC<{orientation: VideoOrientation}> = ({orientation}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const isVertical = orientation === 'vertical';

  const heroSpring = spring({frame, fps, config: {damping: 16, stiffness: 120}});
  const card1 = spring({frame: frame - 90, fps, config: {damping: 15, stiffness: 110}});
  const card2 = spring({frame: frame - 190, fps, config: {damping: 15, stiffness: 110}});
  const card3 = spring({frame: frame - 290, fps, config: {damping: 15, stiffness: 110}});
  const fadeOut = interpolate(frame, [445, 479], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const pulse = 0.65 + 0.35 * Math.sin(frame / 8);

  return (
    <AbsoluteFill
      style={{
        opacity: fadeOut,
        padding: isVertical ? '140px 56px 340px' : '110px 80px 180px',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        boxSizing: 'border-box',
      }}
    >
      {/* Headline */}
      <div
        style={{
          textAlign: 'center',
          opacity: heroSpring,
          transform: `translateY(${interpolate(heroSpring, [0, 1], [24, 0])}px)`,
        }}
      >
        <div
          style={{
            fontSize: isVertical ? 52 : 54,
            fontWeight: 800,
            lineHeight: 1.18,
            letterSpacing: -0.8,
            color: '#F8FAFC',
          }}
        >
          Turn Gemini App Into an Orchestratable Local Agent
        </div>
        <div
          style={{
            marginTop: 12,
            fontSize: isVertical ? 28 : 26,
            color: '#94A3B8',
            fontWeight: 500,
          }}
        >
          把桌面版 Gemini App 变成零弹窗、可编排、跨平台协同的本地开发 Worker
        </div>
      </div>

      {/* Center Hub: Gemini App (Carbon Task Mode) */}
      <div
        style={{
          alignSelf: 'center',
          opacity: heroSpring,
          transform: `scale(${interpolate(heroSpring, [0, 1], [0.88, 1])})`,
          background: 'linear-gradient(135deg, rgba(14, 165, 233, 0.22), rgba(99, 102, 241, 0.22))',
          border: '2px solid rgba(56, 189, 248, 0.75)',
          borderRadius: 28,
          padding: isVertical ? '24px 42px' : '22px 48px',
          boxShadow: `0 0 ${36 * pulse}px rgba(56, 189, 248, 0.35)`,
          textAlign: 'center',
        }}
      >
        <div style={{fontSize: isVertical ? 20 : 17, fontWeight: 700, color: '#7DD3FC', letterSpacing: 1.8}}>
          CORE WORKER ENGINE
        </div>
        <div style={{fontSize: isVertical ? 40 : 36, fontWeight: 800, marginTop: 4}}>
          Gemini Desktop App · Carbon Task Mode
        </div>
        <div style={{fontSize: isVertical ? 22 : 19, color: '#CBD5E1', marginTop: 6}}>
          4 Concurrent Slots · Native Tools · Zero-Popup Sandbox
        </div>
      </div>

      {/* Animated SVG Bus Connectors (Landscape only; Vertical uses vertical spine) */}
      {!isVertical && (
        <svg
          width="1760"
          height="76"
          viewBox="0 0 1760 76"
          style={{alignSelf: 'center', overflow: 'visible'}}
        >
          <path
            d="M 880 0 L 880 34 M 260 34 L 1500 34 M 260 34 L 260 74 M 880 34 L 880 74 M 1500 34 L 1500 74"
            stroke="rgba(56, 189, 248, 0.45)"
            strokeWidth="3"
            fill="none"
            strokeDasharray="8 8"
          />
          <circle cx={260} cy={70} r={6} fill="#38BDF8" opacity={card1} />
          <circle cx={880} cy={70} r={6} fill="#34D399" opacity={card2} />
          <circle cx={1500} cy={70} r={6} fill="#A78BFA" opacity={card3} />
        </svg>
      )}

      {/* Three Pillar Cards */}
      <div
        style={{
          display: 'flex',
          flexDirection: isVertical ? 'column' : 'row',
          justifyContent: 'space-between',
          alignItems: 'stretch',
          gap: isVertical ? 22 : 28,
        }}
      >
        <NodeCard
          badge="01 · Task State Machine"
          title="gemtask + gemwatch"
          subtitle="macOS AX 派活 + 3 秒文件监听唤醒"
          detail="<id>.status.json -> Webhook POST"
          accent="#38BDF8"
          progress={card1}
          isVertical={isVertical}
        />
        <NodeCard
          badge="02 · Google Drive Relay"
          title="gemdrive Sync"
          subtitle="本地仓库打包上云，并行子代理回写校验"
          detail="Drive/gemini-dev/<proj>/ + SHA-256"
          accent="#34D399"
          progress={card2}
          isVertical={isVertical}
        />
        <NodeCard
          badge="03 · Windows Local MCP"
          title="gemini-local-mcp"
          subtitle="补齐 Windows 本地目录读写与白名单命令"
          detail="--root Jail · shell=False Allowlist"
          accent="#A78BFA"
          progress={card3}
          isVertical={isVertical}
        />
      </div>
    </AbsoluteFill>
  );
};
