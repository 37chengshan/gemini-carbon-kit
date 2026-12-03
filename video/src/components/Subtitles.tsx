import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {FONT_SANS, LIGHT_PALETTE, SHADOWS, VideoOrientation, getLayoutMetrics} from '../theme';

interface Cue {
  start: number;
  end: number;
  zh: string;
}

const CUES: Cue[] = [
  {
    start: 0,
    end: 120,
    zh: '告别手动盯窗口——把 Gemini 桌面端变成可编排的本地 Agent',
  },
  {
    start: 120,
    end: 240,
    zh: '01 任务状态机：4 路并发排队，状态落盘自动触发唤醒',
  },
  {
    start: 240,
    end: 360,
    zh: '02 云盘协同：仓库一键打包上云，子代理并行开发回写校验',
  },
  {
    start: 360,
    end: 480,
    zh: '03 Windows 本地 MCP：严格锁死根目录，零外部依赖直跑',
  },
  {
    start: 480,
    end: 720,
    zh: '第一步：gemtask 自动复用授权目录、注入契约，全程零系统弹窗',
  },
  {
    start: 720,
    end: 960,
    zh: '第二步：沙盒内改代码跑通单测，实时打字更新 status.json 与报告',
  },
  {
    start: 960,
    end: 1200,
    zh: '第三步：gemwatch 3 秒倒计时轮询，Webhook 光束秒级唤醒编排器',
  },
  {
    start: 1200,
    end: 1385,
    zh: '第四步：编排器自动推送分支、拉起 PR #128 并点亮绿色通过',
  },
  {
    start: 1385,
    end: 1440,
    zh: 'gemini-carbon-kit 已开源（MIT）· 让本地与云端 Agent 自动闭环',
  },
];

export const Subtitles: React.FC<{orientation: VideoOrientation}> = ({orientation}) => {
  const frame = useCurrentFrame();
  const m = getLayoutMetrics(orientation);
  const active = CUES.find((c) => frame >= c.start && frame < c.end);
  if (!active) {
    return null;
  }

  const fade = interpolate(
    frame,
    [active.start, active.start + 8, active.end - 8, active.end],
    [0, 1, 1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}
  );
  const slideY = interpolate(frame, [active.start, active.start + 10], [10, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        position: 'absolute',
        bottom: m.isVertical ? 176 : 36,
        left: m.isVertical ? 52 : 120,
        right: m.isVertical ? 52 : 120,
        display: 'flex',
        justifyContent: 'center',
        opacity: fade,
        transform: `translateY(${slideY}px)`,
        zIndex: 25,
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          fontFamily: FONT_SANS,
          backgroundColor: 'rgba(255, 255, 255, 0.90)',
          backdropFilter: 'saturate(180%) blur(20px)',
          WebkitBackdropFilter: 'saturate(180%) blur(20px)',
          borderRadius: 999,
          padding: m.isVertical ? '20px 38px' : '16px 40px',
          boxShadow: SHADOWS.md,
          textAlign: 'center',
          maxWidth: m.isVertical ? 976 : 1680,
        }}
      >
        <div
          style={{
            fontSize: m.subtitleZhSize,
            fontWeight: 700,
            letterSpacing: '-0.015em',
            color: LIGHT_PALETTE.inkPrimary,
            lineHeight: 1.32,
          }}
        >
          {active.zh}
        </div>
      </div>
    </div>
  );
};
