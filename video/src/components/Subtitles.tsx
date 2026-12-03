import React from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import type {VideoOrientation} from '../Video';

interface Cue {
  start: number;
  end: number;
  zh: string;
  en: string;
}

const CUES: Cue[] = [
  {
    start: 0,
    end: 150,
    zh: '桌面版 Gemini App 算力充沛，但它原本只是一个孤立的聊天窗口。',
    en: 'The Gemini desktop app has generous capacity, yet starts as an isolated chat window.',
  },
  {
    start: 150,
    end: 290,
    zh: 'gemini-carbon-kit 用三块组件，把它变成可编排、零弹窗的本地 Agent：',
    en: 'gemini-carbon-kit turns it into an orchestratable, zero-popup local agent via 3 pillars:',
  },
  {
    start: 290,
    end: 480,
    zh: 'macOS 任务状态机、Google Drive 云端子代理同步，以及 Windows 本地沙盒 MCP。',
    en: 'macOS Task State Machine, Google Drive Cloud Sync, and a root-jailed Windows Local MCP.',
  },
  {
    start: 480,
    end: 720,
    zh: '第一步：gemtask 自动新建任务、校验 Carbon 模型、复用授权目录并注入零弹窗契约。',
    en: 'Step 1: gemtask opens Task Mode, verifies Carbon, attaches the folder, and injects the contract.',
  },
  {
    start: 720,
    end: 960,
    zh: '第二步：Gemini 在沙盒内自主改代码跑单测，实时更新 status.json 与完成报告。',
    en: 'Step 2: Gemini edits code & runs offline tests, updating status.json and the final .md report.',
  },
  {
    start: 960,
    end: 1200,
    zh: '第三步：gemwatch 每 3 秒扫描状态文件，完成瞬间通过 Webhook 唤醒外部编排器。',
    en: 'Step 3: gemwatch polls status.json every 3 seconds and wakes your orchestrator via webhook.',
  },
  {
    start: 1200,
    end: 1440,
    zh: '第四步：编排器验收报告、执行联网推送并自动创建 PR——全程零权限弹窗打断。',
    en: 'Step 4: The orchestrator verifies the report, pushes the branch, and opens PR #128 automatically.',
  },
];

export const Subtitles: React.FC<{orientation: VideoOrientation}> = ({orientation}) => {
  const frame = useCurrentFrame();
  const isVertical = orientation === 'vertical';
  const active = CUES.find((c) => frame >= c.start && frame < c.end);
  if (!active) {
    return null;
  }

  const fade = interpolate(
    frame,
    [active.start, active.start + 10, active.end - 10, active.end],
    [0, 1, 1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}
  );

  return (
    <div
      style={{
        position: 'absolute',
        // Keep above Douyin bottom overlay controls on 9:16 vertical
        bottom: isVertical ? 170 : 42,
        left: isVertical ? 48 : 140,
        right: isVertical ? 48 : 140,
        display: 'flex',
        justifyContent: 'center',
        opacity: fade,
        zIndex: 25,
      }}
    >
      <div
        style={{
          backgroundColor: 'rgba(2, 6, 23, 0.86)',
          border: '1px solid rgba(148, 163, 184, 0.28)',
          borderRadius: 18,
          padding: isVertical ? '18px 26px' : '14px 30px',
          textAlign: 'center',
          boxShadow: '0 12px 32px rgba(0, 0, 0, 0.55)',
          maxWidth: isVertical ? 960 : 1480,
        }}
      >
        <div
          style={{
            fontSize: isVertical ? 30 : 27,
            fontWeight: 700,
            color: '#F8FAFC',
            lineHeight: 1.38,
          }}
        >
          {active.zh}
        </div>
        <div
          style={{
            marginTop: 6,
            fontSize: isVertical ? 20 : 19,
            fontWeight: 500,
            color: '#94A3B8',
            lineHeight: 1.35,
          }}
        >
          {active.en}
        </div>
      </div>
    </div>
  );
};
