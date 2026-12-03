import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import type {VideoOrientation} from '../Video';

const MONO = '"JetBrains Mono", "SF Mono", Consolas, monospace';

export const DemoScene: React.FC<{orientation: VideoOrientation}> = ({orientation}) => {
  const frame = useCurrentFrame(); // 0 .. 959 inside Sequence
  const {fps} = useVideoConfig();
  const isVertical = orientation === 'vertical';

  // 4 stages * 240 frames (8 seconds each) = 960 frames (32s)
  const stageIndex = Math.min(Math.floor(frame / 240), 3);
  const stageFrame = frame - stageIndex * 240;
  const cardEnter = spring({frame: stageFrame, fps, config: {damping: 16, stiffness: 120}});

  const steps = [
    {num: '01', label: 'Dispatch Task', zh: '派发任务'},
    {num: '02', label: 'Live status.json', zh: '状态流转'},
    {num: '03', label: '3s Watcher Wake', zh: '3 秒唤醒'},
    {num: '04', label: 'Verify & Open PR', zh: '自动验收 PR'},
  ];

  // Stage 2 dynamic status transition
  const statusPhase = stageFrame < 85 ? 0 : stageFrame < 165 ? 1 : 2;
  const statusPayloads = [
    `{\n  "id": "fix-42",\n  "state": "running",\n  "step": "inspecting AST & parser edge cases",\n  "updated": "2026-12-02T19:04:02Z"\n}`,
    `{\n  "id": "fix-42",\n  "state": "running",\n  "step": "running offline unit tests (14/14 ok)",\n  "updated": "2026-12-02T19:05:18Z"\n}`,
    `{\n  "id": "fix-42",\n  "state": "done",\n  "report": ".gemini-tasks/fix-42.md",\n  "updated": "2026-12-02T19:05:40Z"\n}`,
  ];

  // Stage 3 3-second countdown progress
  const ringProgress = interpolate(stageFrame, [15, 105], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const watcherTriggered = stageFrame >= 105;

  return (
    <AbsoluteFill
      style={{
        padding: isVertical ? '140px 56px 350px' : '112px 84px 185px',
        display: 'flex',
        flexDirection: 'column',
        gap: isVertical ? 32 : 28,
        boxSizing: 'border-box',
      }}
    >
      {/* Stepper Header */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          gap: isVertical ? 12 : 20,
        }}
      >
        {steps.map((s, idx) => {
          const active = idx === stageIndex;
          const done = idx < stageIndex;
          const borderCol = active
            ? '#38BDF8'
            : done
            ? 'rgba(52, 211, 153, 0.65)'
            : 'rgba(148, 163, 184, 0.2)';
          return (
            <div
              key={s.num}
              style={{
                flex: 1,
                padding: isVertical ? '16px 14px' : '16px 22px',
                borderRadius: 16,
                backgroundColor: active ? 'rgba(14, 165, 233, 0.16)' : 'rgba(15, 23, 42, 0.72)',
                border: `1.5px solid ${borderCol}`,
                display: 'flex',
                flexDirection: isVertical ? 'column' : 'row',
                alignItems: isVertical ? 'flex-start' : 'center',
                gap: isVertical ? 6 : 14,
              }}
            >
              <span
                style={{
                  fontFamily: MONO,
                  fontSize: isVertical ? 20 : 18,
                  fontWeight: 800,
                  color: active ? '#38BDF8' : done ? '#34D399' : '#64748B',
                }}
              >
                {done ? '✓' : s.num}
              </span>
              <div>
                <div style={{fontSize: isVertical ? 22 : 20, fontWeight: 700, color: '#F8FAFC'}}>
                  {s.zh}
                </div>
                <div style={{fontSize: isVertical ? 16 : 15, color: '#94A3B8'}}>{s.label}</div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Stage Main Workspace Card */}
      <div
        style={{
          flex: 1,
          opacity: cardEnter,
          transform: `translateY(${interpolate(cardEnter, [0, 1], [24, 0])}px)`,
          display: 'flex',
          flexDirection: isVertical ? 'column' : 'row',
          gap: 28,
        }}
      >
        {stageIndex === 0 && (
          <>
            {/* Terminal Dispatch */}
            <div
              style={{
                flex: 1.15,
                backgroundColor: '#090E1A',
                borderRadius: 22,
                border: '1.5px solid rgba(56, 189, 248, 0.4)',
                padding: 32,
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
              }}
            >
              <div>
                <div style={{fontSize: 18, color: '#38BDF8', fontWeight: 700, marginBottom: 18}}>
                  ORCHESTRATOR CLI · DISPATCH
                </div>
                <pre
                  style={{
                    fontFamily: MONO,
                    fontSize: isVertical ? 24 : 22,
                    lineHeight: 1.6,
                    color: '#E2E8F0',
                    margin: 0,
                    whiteSpace: 'pre-wrap',
                  }}
                >
                  {`$ gemtask start \\\n    --folder ~/workspace/payment-api \\\n    --prompt-file specs/fix-42.md \\\n    --id fix-42\n\n`}
                  <span style={{color: '#34D399'}}>
                    {stageFrame > 55
                      ? `{"ok": true, "id": "fix-42", "folder_pick": "kept",\n "report": ".gemini-tasks/fix-42.md"}`
                      : '▋'}
                  </span>
                </pre>
              </div>
              <div
                style={{
                  padding: '14px 18px',
                  borderRadius: 14,
                  backgroundColor: 'rgba(16, 185, 129, 0.12)',
                  border: '1px solid rgba(16, 185, 129, 0.4)',
                  color: '#6EE7B7',
                  fontSize: isVertical ? 22 : 19,
                  fontWeight: 600,
                }}
              >
                Zero-Popup Sandbox · Offline Tools · Slot 1 / 4 Active
              </div>
            </div>

            {/* Simulated Gemini App Window */}
            <div
              style={{
                flex: 0.85,
                backgroundColor: 'rgba(15, 23, 42, 0.9)',
                borderRadius: 22,
                border: '1.5px solid rgba(148, 163, 184, 0.25)',
                padding: 32,
                display: 'flex',
                flexDirection: 'column',
                gap: 18,
              }}
            >
              <div style={{fontSize: 18, color: '#94A3B8', fontWeight: 700}}>
                GEMINI APP · SIDEBAR & COMPOSER
              </div>
              <div
                style={{
                  padding: '16px 20px',
                  borderRadius: 14,
                  backgroundColor: 'rgba(56, 189, 248, 0.12)',
                  border: '1px solid rgba(56, 189, 248, 0.45)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                }}
              >
                <span style={{fontSize: 22, fontWeight: 700}}>fix-42 · Retry Idempotency</span>
                <span
                  style={{
                    padding: '6px 14px',
                    borderRadius: 999,
                    backgroundColor: '#0284C7',
                    fontSize: 17,
                    fontWeight: 700,
                  }}
                >
                  进行中 · Running
                </span>
              </div>
              <div style={{fontSize: 21, color: '#CBD5E1', lineHeight: 1.55}}>
                • Model verified: <strong style={{color: '#38BDF8'}}>Carbon (Task Mode)</strong>
                <br />• Connected folder reused: <code style={{fontFamily: MONO}}>payment-api</code>
                <br />• Status contract footer attached automatically
              </div>
            </div>
          </>
        )}

        {stageIndex === 1 && (
          <>
            {/* Live status.json */}
            <div
              style={{
                flex: 1,
                backgroundColor: '#090E1A',
                borderRadius: 22,
                border: `1.5px solid ${statusPhase === 2 ? '#34D399' : '#38BDF8'}`,
                padding: 32,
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
                    marginBottom: 18,
                  }}
                >
                  <span style={{fontFamily: MONO, fontSize: 20, color: '#7DD3FC', fontWeight: 700}}>
                    .gemini-tasks/fix-42.status.json
                  </span>
                  <span
                    style={{
                      padding: '6px 14px',
                      borderRadius: 999,
                      backgroundColor:
                        statusPhase === 2 ? 'rgba(16, 185, 129, 0.2)' : 'rgba(56, 189, 248, 0.2)',
                      color: statusPhase === 2 ? '#34D399' : '#38BDF8',
                      fontWeight: 700,
                      fontSize: 18,
                    }}
                  >
                    {statusPhase === 2 ? 'STATE: DONE' : `STEP ${statusPhase + 1}/2`}
                  </span>
                </div>
                <pre
                  style={{
                    fontFamily: MONO,
                    fontSize: isVertical ? 24 : 22,
                    lineHeight: 1.6,
                    color: '#F1F5F9',
                    margin: 0,
                    whiteSpace: 'pre-wrap',
                  }}
                >
                  {statusPayloads[statusPhase]}
                </pre>
              </div>
              <div style={{fontSize: 20, color: '#94A3B8'}}>
                Worker updates <code style={{fontFamily: MONO}}>step</code> after every milestone
              </div>
            </div>

            {/* Report .md */}
            <div
              style={{
                flex: 1,
                backgroundColor: 'rgba(15, 23, 42, 0.9)',
                borderRadius: 22,
                border: '1.5px solid rgba(148, 163, 184, 0.28)',
                padding: 32,
                opacity: statusPhase >= 1 ? 1 : 0.45,
              }}
            >
              <div style={{fontFamily: MONO, fontSize: 20, color: '#A78BFA', fontWeight: 700, marginBottom: 16}}>
                .gemini-tasks/fix-42.md
              </div>
              <pre
                style={{
                  fontFamily: MONO,
                  fontSize: isVertical ? 21 : 19,
                  lineHeight: 1.6,
                  color: '#E2E8F0',
                  margin: 0,
                  whiteSpace: 'pre-wrap',
                }}
              >
                {`# Task Report: fix-42\n- Added idempotency key lock in retry.py\n- Verified: 14/14 offline unit tests passed\n- Remaining: hand off branch publish to orchestrator\n\n`}
                {statusPhase === 2 && (
                  <span style={{color: '#34D399', fontWeight: 800}}>STATUS: DONE</span>
                )}
              </pre>
            </div>
          </>
        )}

        {stageIndex === 2 && (
          <div
            style={{
              flex: 1,
              backgroundColor: '#090E1A',
              borderRadius: 24,
              border: '1.5px solid rgba(52, 211, 153, 0.5)',
              padding: isVertical ? 36 : 44,
              display: 'flex',
              flexDirection: isVertical ? 'column' : 'row',
              alignItems: 'center',
              justifyContent: 'space-around',
              gap: 32,
            }}
          >
            {/* 3.0s Watcher Radar */}
            <div style={{textAlign: 'center'}}>
              <svg width="230" height="230" viewBox="0 0 230 230">
                <circle
                  cx="115"
                  cy="115"
                  r="92"
                  stroke="rgba(56, 189, 248, 0.18)"
                  strokeWidth="14"
                  fill="none"
                />
                <circle
                  cx="115"
                  cy="115"
                  r="92"
                  stroke={watcherTriggered ? '#34D399' : '#38BDF8'}
                  strokeWidth="14"
                  fill="none"
                  strokeDasharray={2 * Math.PI * 92}
                  strokeDashoffset={2 * Math.PI * 92 * (1 - ringProgress)}
                  strokeLinecap="round"
                  transform="rotate(-90 115 115)"
                />
                <text
                  x="115"
                  y="110"
                  textAnchor="middle"
                  fill="#F8FAFC"
                  fontSize="40"
                  fontWeight="800"
                >
                  {(ringProgress * 3.0).toFixed(1)}s
                </text>
                <text x="115" y="144" textAnchor="middle" fill="#94A3B8" fontSize="18" fontWeight="600">
                  gemwatch loop
                </text>
              </svg>
            </div>

            {/* Event Card */}
            <div style={{flex: 1, maxWidth: 880}}>
              <div style={{fontSize: 20, fontWeight: 700, color: '#34D399', marginBottom: 12}}>
                {watcherTriggered
                  ? '✓ EVENT DISPATCHED TO ORCHESTRATOR (SECRET URL REDACTED)'
                  : 'WATCHING .gemini-tasks/*.status.json EVERY 3.0 SECONDS...'}
              </div>
              <pre
                style={{
                  fontFamily: MONO,
                  fontSize: isVertical ? 23 : 21,
                  lineHeight: 1.6,
                  backgroundColor: 'rgba(15, 23, 42, 0.95)',
                  padding: 24,
                  borderRadius: 18,
                  border: '1px solid rgba(52, 211, 153, 0.35)',
                  color: '#E2E8F0',
                  margin: 0,
                  whiteSpace: 'pre-wrap',
                }}
              >
                {`{\n  "event": "task.finished",\n  "id": "fix-42",\n  "state": "done",\n  "report": ".gemini-tasks/fix-42.md",\n  "latency": "2.4s"\n}`}
              </pre>
            </div>
          </div>
        )}

        {stageIndex === 3 && (
          <div
            style={{
              flex: 1,
              backgroundColor: 'rgba(15, 23, 42, 0.92)',
              borderRadius: 24,
              border: '2px solid rgba(167, 139, 250, 0.65)',
              padding: isVertical ? 36 : 44,
              display: 'flex',
              flexDirection: 'column',
              justifyContent: 'space-between',
            }}
          >
            <div
              style={{
                display: 'flex',
                flexDirection: isVertical ? 'column' : 'row',
                justifyContent: 'space-between',
                alignItems: isVertical ? 'flex-start' : 'center',
                gap: 16,
              }}
            >
              <div>
                <div style={{fontSize: 19, color: '#A78BFA', fontWeight: 700, letterSpacing: 1.4}}>
                  ORCHESTRATOR FOLLOW-THROUGH · AUTOMATED PR DELIVERY
                </div>
                <div style={{fontSize: isVertical ? 38 : 36, fontWeight: 800, marginTop: 6}}>
                  Pull Request #128 · Fix Retry Idempotency Race
                </div>
              </div>
              <div
                style={{
                  padding: '10px 22px',
                  borderRadius: 999,
                  backgroundColor: '#10B981',
                  color: '#022C22',
                  fontSize: 20,
                  fontWeight: 800,
                }}
              >
                READY · 14/14 CHECKS GREEN
              </div>
            </div>

            <div
              style={{
                display: 'flex',
                flexDirection: isVertical ? 'column' : 'row',
                gap: 20,
              }}
            >
              <div
                style={{
                  flex: 1,
                  backgroundColor: '#090E1A',
                  padding: 24,
                  borderRadius: 18,
                  border: '1px solid rgba(148, 163, 184, 0.22)',
                }}
              >
                <div style={{fontSize: 18, color: '#38BDF8', fontWeight: 700}}>1. Acknowledge Worker</div>
                <div style={{fontFamily: MONO, fontSize: 21, color: '#E2E8F0', marginTop: 10}}>
                  gemtask ack fix-42
                </div>
                <div style={{fontSize: 18, color: '#94A3B8', marginTop: 8}}>
                  Marks slot free & dispatches next queued task
                </div>
              </div>

              <div
                style={{
                  flex: 1,
                  backgroundColor: '#090E1A',
                  padding: 24,
                  borderRadius: 18,
                  border: '1px solid rgba(52, 211, 153, 0.35)',
                }}
              >
                <div style={{fontSize: 18, color: '#34D399', fontWeight: 700}}>2. Branch & Pull Request</div>
                <div style={{fontFamily: MONO, fontSize: 21, color: '#E2E8F0', marginTop: 10}}>
                  fix/retry-idempotency → main (#128)
                </div>
                <div style={{fontSize: 18, color: '#94A3B8', marginTop: 8}}>
                  Report summary attached · CI suite green
                </div>
              </div>
            </div>

            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                paddingTop: 8,
              }}
            >
              <span style={{fontSize: isVertical ? 26 : 24, fontWeight: 700, color: '#7DD3FC'}}>
                gemini-carbon-kit · macOS + Google Drive + Windows MCP
              </span>
              <span style={{fontFamily: MONO, fontSize: 20, color: '#94A3B8'}}>
                MIT Licensed
              </span>
            </div>
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};
