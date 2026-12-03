import React from 'react';
import {useCurrentFrame} from 'remotion';
import {FONT_MONO, FONT_SANS, MAC_SHADOWS, VideoOrientation, safeEnvelope} from '../theme';

interface SubtitleCue {
  start: number;
  end: number;
  stepTag: string;
  caption: string;
}

const CUES: SubtitleCue[] = [
  {
    start: 10,
    end: 208,
    stepTag: '01 / 06 · gemtask',
    caption: '终端执行 gemtask start，复用已授权目录并自动注入任务契约',
  },
  {
    start: 214,
    end: 434,
    stepTag: '02 / 06 · Gemini App',
    caption: 'Gemini 任务模式自动拉起会话，离线改代码跑单测全程零弹窗',
  },
  {
    start: 440,
    end: 654,
    stepTag: '03 / 06 · status.json',
    caption: '.gemini-tasks/status.json 实时跟进步骤，完成后写入报告与 done',
  },
  {
    start: 660,
    end: 850,
    stepTag: '04 / 06 · gemwatch',
    caption: 'gemwatch 每 3 秒轮询状态文件，捕获完成态立即投递 Webhook',
  },
  {
    start: 855,
    end: 1025,
    stepTag: '05 / 06 · Orca Wake',
    caption: 'Orca 收到通知秒级唤醒，在沙盒外推送分支、创建 PR 并释放槽位',
  },
  {
    start: 1030,
    end: 1218,
    stepTag: '06 / 06 · PR #128',
    caption: 'GitHub PR #128 自动打开并通过 14 项检查，完成本地开发闭环',
  },
];

export const Subtitles: React.FC<{orientation: VideoOrientation}> = ({orientation}) => {
  const frame = useCurrentFrame();
  const isVertical = orientation === 'vertical';

  const active = CUES.find((c) => frame >= c.start && frame < c.end);
  if (!active) {
    return null;
  }

  const alpha = safeEnvelope(frame, active.start, 8, 8, active.end);

  return (
    <>
      {/* Subtle Corner HUD Tag */}
      <div
        style={{
          position: 'absolute',
          top: isVertical ? 68 : 42,
          right: isVertical ? 36 : 28,
          zIndex: 80,
          opacity: alpha,
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            padding: isVertical ? '6px 14px' : '4px 11px',
            borderRadius: 999,
            backgroundColor: 'rgba(255, 255, 255, 0.82)',
            backdropFilter: 'blur(14px) saturate(180%)',
            WebkitBackdropFilter: 'blur(14px) saturate(180%)',
            boxShadow: '0 2px 10px rgba(15, 23, 42, 0.08), 0 0 0 1px rgba(15, 23, 42, 0.07)',
            fontFamily: FONT_MONO,
            fontSize: isVertical ? 16 : 12.5,
            fontWeight: 600,
            color: '#334155',
            letterSpacing: '-0.01em',
          }}
        >
          {active.stepTag}
        </div>
      </div>

      {/* Compact Frosted Bottom Caption Pill */}
      <div
        style={{
          position: 'absolute',
          bottom: isVertical ? 248 : 26,
          left: isVertical ? 36 : 160,
          right: isVertical ? 36 : 160,
          display: 'flex',
          justifyContent: 'center',
          opacity: alpha,
          zIndex: 80,
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            padding: isVertical ? '10px 22px' : '7px 20px',
            borderRadius: 999,
            backgroundColor: 'rgba(15, 23, 42, 0.78)',
            backdropFilter: 'blur(16px) saturate(160%)',
            WebkitBackdropFilter: 'blur(16px) saturate(160%)',
            boxShadow: MAC_SHADOWS.captionPill,
            fontFamily: FONT_SANS,
            fontSize: isVertical ? 24 : 18.5,
            fontWeight: 500,
            color: 'rgba(248, 250, 252, 0.96)',
            letterSpacing: '0.005em',
            lineHeight: 1.35,
            textAlign: 'center',
            maxWidth: isVertical ? 980 : 1280,
          }}
        >
          {active.caption}
        </div>
      </div>
    </>
  );
};
