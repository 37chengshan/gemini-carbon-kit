import React from 'react';
import {random, spring} from 'remotion';
import {DESKTOP_THEME, FONT_MONO, FONT_SANS, safeInterpolate} from '../theme';

/* -------------------------------------------------------------------------- */
/* Deterministic Humanized Typewriter Helper                                  */
/* -------------------------------------------------------------------------- */
export function getTypedSlice(
  text: string,
  frame: number,
  startFrame: number,
  charsPerFrame = 0.78
): {shown: string; done: boolean; typing: boolean; finishFrame: number} {
  const chars = Array.from(text);
  let cursor = startFrame;
  let visible = 0;

  for (let i = 0; i < chars.length; i++) {
    const ch = chars[i];
    const jitter = 0.72 + 0.56 * random(`k4-type-${i}-${ch}`);
    const pause = ch === ' ' ? 1.55 : ch === '-' && chars[i + 1] === '-' ? 1.45 : 1.0;
    cursor += (1 / charsPerFrame) * jitter * pause;
    if (frame >= cursor) {
      visible = i + 1;
    }
  }

  return {
    shown: chars.slice(0, visible).join(''),
    done: visible >= chars.length,
    typing: frame >= startFrame && visible < chars.length,
    finishFrame: cursor,
  };
}

/* -------------------------------------------------------------------------- */
/* 1. Terminal Window Content (Tab 1: gemtask CLI · Tab 2: gemwatch 3s loop)  */
/* -------------------------------------------------------------------------- */
const GEMTASK_CMD =
  'gemtask start --folder ~/code/payment-api --prompt-file specs/fix-42.md --id fix-42';

interface WatchLogRow {
  atFrame: number;
  ts: string;
  tag: 'poll' | 'skip' | 'diff' | 'post' | 'notified';
  text: string;
  highlight?: boolean;
}

const WATCH_LOGS: WatchLogRow[] = [
  {
    atFrame: 640,
    ts: '01:04:03',
    tag: 'poll',
    text: 'scanning 2 active tasks in .gemini-tasks/ (interval=3.0s)',
  },
  {
    atFrame: 652,
    ts: '01:04:03',
    tag: 'skip',
    text: 'docs-19  state=running  step="packing Drive snapshot"',
  },
  {
    atFrame: 668,
    ts: '01:04:06',
    tag: 'poll',
    text: 'scanning 2 active tasks in .gemini-tasks/',
  },
  {
    atFrame: 682,
    ts: '01:04:06',
    tag: 'skip',
    text: 'fix-42   state=running  step="14/14 offline pytest passed"',
  },
  {
    atFrame: 716,
    ts: '01:04:09',
    tag: 'poll',
    text: 'scanning 2 active tasks in .gemini-tasks/',
  },
  {
    atFrame: 746,
    ts: '01:04:12',
    tag: 'diff',
    text: 'fix-42   running → done  (report verified: STATUS: DONE)',
  },
  {
    atFrame: 766,
    ts: '01:04:12',
    tag: 'post',
    text: 'POST <webhook-redacted>  200 OK  (38ms · payload=186B)',
  },
  {
    atFrame: 784,
    ts: '01:04:12',
    tag: 'notified',
    text: '2026-12-03 01:04:12 notified fix-42 done  [saved gemwatch-sent.json]',
    highlight: true,
  },
  {
    atFrame: 822,
    ts: '01:04:15',
    tag: 'poll',
    text: 'fix-42 already in sent_ids; waiting for gemtask ack...',
  },
];

export const TerminalWindowContent: React.FC<{
  frame: number;
  fps: number;
  activeTab: 'gemtask' | 'gemwatch';
}> = ({frame, fps, activeTab}) => {
  const typed = getTypedSlice(GEMTASK_CMD, frame, 36, 0.86);
  const enterPressed = frame >= 148;
  const showJsonOut = frame >= 154;
  const showVerifyOut = frame >= 170;

  const caretBlink = typed.typing ? true : Math.floor(Math.max(0, frame) / 15) % 2 === 0;

  // Smooth spring scroll for gemwatch logs once > 6 visible lines
  const visibleLogs = WATCH_LOGS.filter((row) => frame >= row.atFrame);
  const maxRowsInViewport = 6;
  const rowHeight = 28;
  let scrollOffsetPx = 0;
  for (let i = maxRowsInViewport; i < WATCH_LOGS.length; i++) {
    const dt = frame - WATCH_LOGS[i].atFrame;
    if (dt > 0) {
      const sp = spring({
        frame: dt,
        fps,
        config: {mass: 0.8, stiffness: 220, damping: 24},
      });
      scrollOffsetPx += rowHeight * sp;
    }
  }

  const tagStyle = (tag: WatchLogRow['tag']): {bg: string; color: string} => {
    switch (tag) {
      case 'notified':
        return {bg: 'rgba(22, 163, 74, 0.14)', color: '#15803D'};
      case 'post':
      case 'diff':
        return {bg: 'rgba(37, 99, 235, 0.12)', color: '#1D4ED8'};
      default:
        return {bg: 'rgba(15, 23, 42, 0.06)', color: '#64748B'};
    }
  };

  return (
    <div
      style={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        backgroundColor: DESKTOP_THEME.terminalBg,
        fontFamily: FONT_MONO,
        fontSize: 13,
        color: DESKTOP_THEME.inkPrimary,
      }}
    >
      {/* Realistic macOS Terminal Tab Bar */}
      <div
        style={{
          height: 30,
          display: 'flex',
          backgroundColor: DESKTOP_THEME.terminalHeaderBg,
          borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
          fontSize: 11.5,
          fontFamily: FONT_SANS,
        }}
      >
        <div
          style={{
            flex: 1,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 6,
            backgroundColor: activeTab === 'gemtask' ? DESKTOP_THEME.terminalBg : 'transparent',
            borderRight: `1px solid ${DESKTOP_THEME.borderSubtle}`,
            fontWeight: activeTab === 'gemtask' ? 600 : 450,
            color: activeTab === 'gemtask' ? DESKTOP_THEME.inkPrimary : DESKTOP_THEME.inkMuted,
          }}
        >
          <span style={{fontFamily: FONT_MONO, fontSize: 10.5, color: '#2563EB'}}>⌘1</span>
          <span>zsh — ~/code/payment-api</span>
        </div>
        <div
          style={{
            flex: 1,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 6,
            backgroundColor: activeTab === 'gemwatch' ? DESKTOP_THEME.terminalBg : 'transparent',
            fontWeight: activeTab === 'gemwatch' ? 600 : 450,
            color: activeTab === 'gemwatch' ? DESKTOP_THEME.inkPrimary : DESKTOP_THEME.inkMuted,
          }}
        >
          <span
            style={{
              width: 6,
              height: 6,
              borderRadius: '50%',
              backgroundColor: frame >= 784 ? '#16A34A' : '#2563EB',
            }}
          />
          <span>gemwatch — 3.0s watcher</span>
        </div>
      </div>

      {/* Terminal Body */}
      {activeTab === 'gemtask' ? (
        <div style={{padding: '16px 20px', lineHeight: 1.62, flex: 1}}>
          <div style={{color: DESKTOP_THEME.inkMuted, fontSize: 12, marginBottom: 8}}>
            # Dispatch coding task to macOS Gemini App (Carbon Task Mode)
          </div>

          {/* Prompt + Typed Command */}
          <div style={{wordBreak: 'break-all'}}>
            <span style={{color: '#16A34A', fontWeight: 700}}>cc@mac-studio</span>{' '}
            <span style={{color: '#2563EB', fontWeight: 600}}>payment-api</span>{' '}
            <span style={{color: DESKTOP_THEME.inkMuted}}>%</span>{' '}
            <span style={{color: DESKTOP_THEME.inkPrimary, fontWeight: 550}}>
              {typed.shown}
            </span>
            {!enterPressed && (
              <span
                style={{
                  display: 'inline-block',
                  width: 7.5,
                  height: 15,
                  verticalAlign: 'text-bottom',
                  marginLeft: 2,
                  backgroundColor: '#2563EB',
                  opacity: caretBlink ? 0.85 : 0,
                }}
              />
            )}
          </div>

          {/* Real JSON stdout from _cmd_start */}
          {showJsonOut && (
            <div
              style={{
                marginTop: 12,
                padding: '10px 14px',
                borderRadius: 8,
                backgroundColor: DESKTOP_THEME.codeBlockBg,
                border: `1px solid ${DESKTOP_THEME.borderSubtle}`,
                fontSize: 12.2,
                lineHeight: 1.55,
              }}
            >
              <div>
                <span style={{color: '#64748B'}}>{'{'}</span>
                <span style={{color: '#0F172A'}}>&quot;ok&quot;</span>:{' '}
                <span style={{color: '#16A34A', fontWeight: 700}}>true</span>,{' '}
                <span style={{color: '#0F172A'}}>&quot;id&quot;</span>:{' '}
                <span style={{color: '#2563EB'}}>&quot;fix-42&quot;</span>,{' '}
                <span style={{color: '#0F172A'}}>&quot;conv&quot;</span>:{' '}
                <span style={{color: '#2563EB'}}>&quot;c_8f42a9&quot;</span>,
              </div>
              <div>
                {' '}
                <span style={{color: '#0F172A'}}>&quot;folder_pick&quot;</span>:{' '}
                <span style={{color: '#16A34A'}}>&quot;kept&quot;</span>,{' '}
                <span style={{color: '#0F172A'}}>&quot;report&quot;</span>:{' '}
                <span style={{color: '#475569'}}>
                  &quot;~/code/payment-api/.gemini-tasks/fix-42.md&quot;
                </span>
                <span style={{color: '#64748B'}}>{'}'}</span>
              </div>
            </div>
          )}

          {showVerifyOut && (
            <div
              style={{
                marginTop: 10,
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                fontSize: 12,
                color: '#15803D',
                fontWeight: 600,
              }}
            >
              <span>✓ Slot 2/4 active</span>
              <span style={{color: '#CBD5E1'}}>·</span>
              <span>Folder reused (kept)</span>
              <span style={{color: '#CBD5E1'}}>·</span>
              <span>Zero OS popups</span>
            </div>
          )}

          {showVerifyOut && (
            <div style={{marginTop: 8}}>
              <span style={{color: '#16A34A', fontWeight: 700}}>cc@mac-studio</span>{' '}
              <span style={{color: '#2563EB', fontWeight: 600}}>payment-api</span>{' '}
              <span style={{color: DESKTOP_THEME.inkMuted}}>%</span>{' '}
              <span
                style={{
                  display: 'inline-block',
                  width: 7.5,
                  height: 15,
                  verticalAlign: 'text-bottom',
                  backgroundColor: '#2563EB',
                  opacity: caretBlink ? 0.75 : 0,
                }}
              />
            </div>
          )}
        </div>
      ) : (
        <div
          style={{
            padding: '14px 18px',
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              paddingBottom: 8,
              marginBottom: 8,
              borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
              fontSize: 12,
            }}
          >
            <span>
              <span style={{color: '#16A34A', fontWeight: 700}}>$</span> python3 gemwatch.py
              --interval 3.0
            </span>
            <span
              style={{
                fontSize: 11,
                padding: '2px 8px',
                borderRadius: 999,
                backgroundColor: DESKTOP_THEME.greenSoft,
                color: '#15803D',
                fontWeight: 600,
              }}
            >
              webhook: redacted ✓
            </span>
          </div>

          <div
            style={{
              flex: 1,
              overflow: 'hidden',
              position: 'relative',
              WebkitMaskImage:
                'linear-gradient(to bottom, rgba(0,0,0,0.35) 0%, black 12%, black 100%)',
              maskImage:
                'linear-gradient(to bottom, rgba(0,0,0,0.35) 0%, black 12%, black 100%)',
            }}
          >
            <div style={{transform: `translate3d(0, -${scrollOffsetPx}px, 0)`}}>
              {visibleLogs.map((row, idx) => {
                const age = frame - row.atFrame;
                const rowFade = safeInterpolate(age, [0, 8], [0, 1]);
                const flash = row.highlight
                  ? safeInterpolate(age, [0, 6, 45], [0, 1, 0.35])
                  : 0;
                const badge = tagStyle(row.tag);

                return (
                  <div
                    key={idx}
                    style={{
                      height: rowHeight,
                      display: 'flex',
                      alignItems: 'center',
                      gap: 9,
                      padding: '0 8px',
                      borderRadius: 6,
                      opacity: rowFade,
                      backgroundColor: row.highlight
                        ? `rgba(22, 163, 74, ${(0.22 * flash).toFixed(3)})`
                        : 'transparent',
                      borderLeft: row.highlight
                        ? '2.5px solid #16A34A'
                        : '2.5px solid transparent',
                      fontSize: 12,
                      whiteSpace: 'nowrap',
                    }}
                  >
                    <span style={{color: DESKTOP_THEME.inkSubtle, fontVariantNumeric: 'tabular-nums'}}>
                      {row.ts}
                    </span>
                    <span
                      style={{
                        padding: '1px 6px',
                        borderRadius: 4,
                        backgroundColor: badge.bg,
                        color: badge.color,
                        fontSize: 10.5,
                        fontWeight: 700,
                        textTransform: 'uppercase',
                      }}
                    >
                      {row.tag}
                    </span>
                    <span
                      style={{
                        color: row.highlight ? '#14532D' : DESKTOP_THEME.inkSecondary,
                        fontWeight: row.highlight ? 700 : 450,
                      }}
                    >
                      {row.text}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 2. Gemini Desktop App Window Content (Realistic Light Task Mode UI)        */
/* -------------------------------------------------------------------------- */
interface ToolStepItem {
  appearFrame: number;
  doneFrame: number;
  tool: string;
  target: string;
  detail: string;
}

const GEMINI_STEPS: ToolStepItem[] = [
  {
    appearFrame: 235,
    doneFrame: 258,
    tool: 'write_to_file',
    target: '.gemini-tasks/fix-42.status.json',
    detail: 'state="running" · step="定位 retry.py 并发竞态"',
  },
  {
    appearFrame: 266,
    doneFrame: 294,
    tool: 'view_file',
    target: 'src/payment_api/retry.py',
    detail: 'Read lines 1–142 · inspect non-atomic token check',
  },
  {
    appearFrame: 302,
    doneFrame: 342,
    tool: 'replace_file_content',
    target: 'src/payment_api/retry.py',
    detail: '+38 −9 · guard idempotency key with atomic CAS lock',
  },
  {
    appearFrame: 350,
    doneFrame: 404,
    tool: 'run_command',
    target: 'dev-env pytest -q',
    detail: 'RequiresNetworkAccess=false · 14 passed in 0.82s (0 popups)',
  },
  {
    appearFrame: 552,
    doneFrame: 578,
    tool: 'write_to_file',
    target: 'fix-42.md + fix-42.status.json',
    detail: 'STATUS: DONE · state="done" · GEMINI_TASK_DONE fix-42',
  },
];

export const GeminiAppWindowContent: React.FC<{frame: number}> = ({frame}) => {
  const taskCreated = frame >= 158;
  const taskFinished = frame >= 578;

  const sidebarItems = [
    ...(taskCreated
      ? [
          {
            id: 'fix-42',
            title: 'fix-42 · Retry 幂等锁修复',
            status: taskFinished ? '准备就绪' : '进行中',
            running: !taskFinished,
            selected: true,
          },
        ]
      : []),
    {
      id: 'docs-19',
      title: 'docs-19 · Drive 子代理快照校验',
      status: '进行中',
      running: true,
      selected: !taskCreated,
    },
    {
      id: 'mcp-07',
      title: 'mcp-07 · Win --root 路径逃逸单测',
      status: '准备就绪',
      running: false,
      selected: false,
    },
    {
      id: 'api-31',
      title: 'api-31 · Webhook 超时重试退避',
      status: '准备就绪',
      running: false,
      selected: false,
    },
  ];

  return (
    <div style={{flex: 1, display: 'flex', backgroundColor: '#FFFFFF', fontSize: 13}}>
      {/* Left Sidebar (236px, realistic macOS Gemini sidebar) */}
      <div
        style={{
          width: 236,
          backgroundColor: DESKTOP_THEME.sidebarBg,
          borderRight: `1px solid ${DESKTOP_THEME.borderSubtle}`,
          padding: '12px 10px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          flexShrink: 0,
        }}
      >
        <div>
          {/* New Chat Button */}
          <div
            style={{
              padding: '7px 10px',
              borderRadius: 8,
              backgroundColor: '#FFFFFF',
              border: `1px solid ${DESKTOP_THEME.borderSubtle}`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              fontSize: 12,
              fontWeight: 600,
              color: DESKTOP_THEME.inkPrimary,
              marginBottom: 12,
            }}
          >
            <span>+ 发起新对话</span>
            <span style={{fontFamily: FONT_MONO, fontSize: 10.5, color: DESKTOP_THEME.inkSubtle}}>
              ⌘N
            </span>
          </div>

          <div
            style={{
              fontSize: 10.5,
              fontWeight: 650,
              color: DESKTOP_THEME.inkSubtle,
              padding: '0 6px 6px',
              letterSpacing: '0.03em',
            }}
          >
            任务会话 · CARBON SLOTS ({taskCreated && !taskFinished ? '2/4' : '1/4'})
          </div>

          <div style={{display: 'flex', flexDirection: 'column', gap: 4}}>
            {sidebarItems.map((conv) => (
              <div
                key={conv.id}
                style={{
                  padding: '8px 9px',
                  borderRadius: 8,
                  backgroundColor: conv.selected ? '#E8F0FE' : 'transparent',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 3,
                }}
              >
                <div
                  style={{
                    fontSize: 12,
                    fontWeight: conv.selected ? 650 : 500,
                    color: conv.selected ? '#1967D2' : DESKTOP_THEME.inkPrimary,
                    whiteSpace: 'nowrap',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  {conv.title}
                </div>
                <div style={{display: 'flex', alignItems: 'center', gap: 5, fontSize: 10.5}}>
                  <span
                    style={{
                      width: 6,
                      height: 6,
                      borderRadius: '50%',
                      backgroundColor: conv.running ? '#2563EB' : '#16A34A',
                    }}
                  />
                  <span
                    style={{
                      color: conv.running ? '#2563EB' : '#15803D',
                      fontWeight: 600,
                    }}
                  >
                    {conv.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Bottom 4-Slot Concurrency Meter */}
        <div
          style={{
            padding: '8px 10px',
            borderRadius: 8,
            backgroundColor: '#FFFFFF',
            border: `1px solid ${DESKTOP_THEME.borderSubtle}`,
            fontSize: 11,
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              color: DESKTOP_THEME.inkSecondary,
              fontWeight: 600,
              marginBottom: 6,
            }}
          >
            <span>并发池</span>
            <span style={{fontFamily: FONT_MONO}}>max_running: 4</span>
          </div>
          <div style={{display: 'flex', gap: 5}}>
            {[0, 1, 2, 3].map((slot) => {
              const busy = slot === 0 || (slot === 1 && taskCreated && !taskFinished);
              return (
                <div
                  key={slot}
                  style={{
                    flex: 1,
                    height: 5,
                    borderRadius: 99,
                    backgroundColor: busy ? '#2563EB' : '#E2E8F0',
                  }}
                />
              );
            })}
          </div>
        </div>
      </div>

      {/* Right Main Task Session Stream */}
      <div style={{flex: 1, padding: '14px 18px', display: 'flex', flexDirection: 'column', gap: 10}}>
        {/* Top Mode & Connected Folder Bar */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            paddingBottom: 10,
            borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
          }}
        >
          <div style={{display: 'flex', alignItems: 'center', gap: 8}}>
            <span
              style={{
                padding: '3px 9px',
                borderRadius: 6,
                backgroundColor: '#EFF6FF',
                color: '#1D4ED8',
                fontSize: 11.5,
                fontWeight: 650,
              }}
            >
              Task Mode
            </span>
            <span
              style={{
                padding: '3px 9px',
                borderRadius: 6,
                backgroundColor: '#F5F3FF',
                color: '#6D28D9',
                fontFamily: FONT_MONO,
                fontSize: 11.5,
                fontWeight: 650,
              }}
            >
              Carbon
            </span>
            <span
              style={{
                padding: '3px 9px',
                borderRadius: 6,
                backgroundColor: '#F1F5F9',
                color: DESKTOP_THEME.inkSecondary,
                fontFamily: FONT_MONO,
                fontSize: 11.5,
                fontWeight: 550,
              }}
            >
              📁 payment-api (kept)
            </span>
          </div>

          <span
            style={{
              fontSize: 11,
              fontFamily: FONT_MONO,
              color: '#15803D',
              backgroundColor: DESKTOP_THEME.greenSoft,
              padding: '2px 8px',
              borderRadius: 999,
              fontWeight: 600,
            }}
          >
            0 Approval Popups
          </span>
        </div>

        {/* Dispatched Task Prompt Bubble */}
        {taskCreated ? (
          <>
            <div
              style={{
                alignSelf: 'flex-end',
                maxWidth: '90%',
                padding: '9px 13px',
                borderRadius: '12px 12px 3px 12px',
                backgroundColor: '#F1F5F9',
                fontSize: 12.2,
                color: DESKTOP_THEME.inkPrimary,
                lineHeight: 1.45,
              }}
            >
              <span style={{fontWeight: 650}}>修复 payment-api 并发重试幂等竞态</span>（任务编号：
              <span style={{fontFamily: FONT_MONO, color: '#2563EB'}}>fix-42</span>）· 离线跑通
              pytest 并维护 <span style={{fontFamily: FONT_MONO}}>.gemini-tasks/fix-42.status.json</span>
            </div>

            {/* Tool Execution Stream */}
            <div style={{display: 'flex', flexDirection: 'column', gap: 6, marginTop: 2}}>
              {GEMINI_STEPS.map((st, idx) => {
                if (frame < st.appearFrame) return null;
                const isDone = frame >= st.doneFrame;
                const appearAlpha = safeInterpolate(
                  frame,
                  [st.appearFrame, st.appearFrame + 8],
                  [0, 1]
                );

                return (
                  <div
                    key={idx}
                    style={{
                      opacity: appearAlpha,
                      padding: '7px 11px',
                      borderRadius: 8,
                      backgroundColor: isDone ? '#FAFBFD' : '#EFF6FF',
                      border: `1px solid ${
                        isDone ? DESKTOP_THEME.borderSubtle : DESKTOP_THEME.blueBorder
                      }`,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                      fontSize: 11.8,
                    }}
                  >
                    <div style={{display: 'flex', alignItems: 'center', gap: 8, minWidth: 0}}>
                      <span
                        style={{
                          width: 15,
                          height: 15,
                          borderRadius: '50%',
                          backgroundColor: isDone ? '#DCFCE7' : '#DBEAFE',
                          color: isDone ? '#15803D' : '#2563EB',
                          display: 'inline-flex',
                          alignItems: 'center',
                          justifyContent: 'center',
                          fontSize: 10,
                          fontWeight: 800,
                          flexShrink: 0,
                        }}
                      >
                        {isDone ? '✓' : '⋯'}
                      </span>
                      <span
                        style={{
                          fontFamily: FONT_MONO,
                          fontWeight: 650,
                          color: '#1E293B',
                          flexShrink: 0,
                        }}
                      >
                        {st.tool}
                      </span>
                      <span
                        style={{
                          color: DESKTOP_THEME.inkMuted,
                          whiteSpace: 'nowrap',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                        }}
                      >
                        {st.detail}
                      </span>
                    </div>
                    <span
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: 10.8,
                        color: DESKTOP_THEME.inkSubtle,
                        flexShrink: 0,
                      }}
                    >
                      {st.target}
                    </span>
                  </div>
                );
              })}
            </div>

            {taskFinished && (
              <div
                style={{
                  marginTop: 'auto',
                  padding: '7px 12px',
                  borderRadius: 8,
                  backgroundColor: DESKTOP_THEME.greenSoft,
                  border: `1px solid ${DESKTOP_THEME.greenBorder}`,
                  fontFamily: FONT_MONO,
                  fontSize: 11.8,
                  fontWeight: 700,
                  color: '#15803D',
                  display: 'flex',
                  justifyContent: 'space-between',
                }}
              >
                <span>GEMINI_TASK_DONE fix-42</span>
                <span>14/14 tests passed</span>
              </div>
            )}
          </>
        ) : (
          <div
            style={{
              flex: 1,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: DESKTOP_THEME.inkSubtle,
              fontSize: 13,
            }}
          >
            Ready in Task Mode · Waiting for gemtask dispatch...
          </div>
        )}
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 3. Finder + Code Editor Window (.gemini-tasks/status.json live mutation)   */
/* -------------------------------------------------------------------------- */
export const EditorFinderWindowContent: React.FC<{frame: number}> = ({frame}) => {
  // Phase 1 (<505): step = inspecting retry.py
  // Phase 2 (505..568): step = 14/14 offline pytest passed
  // Phase 3 (>=568): state = "done" + report = ".../fix-42.md" + STATUS: DONE
  const phase = frame >= 568 ? 3 : frame >= 505 ? 2 : 1;
  const changeStart = phase === 3 ? 568 : phase === 2 ? 505 : 445;
  const pulse = safeInterpolate(frame - changeStart, [0, 5, 36], [0, 1, 0.18]);

  const isDone = phase === 3;
  const stateValue = isDone ? '"done"' : '"running"';
  const stepOrReportKey = isDone ? '"report"' : '"step"';
  const stepOrReportVal = isDone
    ? '"~/code/payment-api/.gemini-tasks/fix-42.md"'
    : phase === 2
      ? '"14/14 离线单测通过，正在生成验收报告"'
      : '"定位 retry.py 并发竞态并写入原子锁"';
  const updatedVal = isDone
    ? '"2026-12-03T01:04:11-08:00"'
    : phase === 2
      ? '"2026-12-03T01:04:08-08:00"'
      : '"2026-12-03T01:03:54-08:00"';

  return (
    <div style={{flex: 1, display: 'flex', backgroundColor: '#FFFFFF', fontSize: 12.5}}>
      {/* Left Finder / Project Tree Sidebar */}
      <div
        style={{
          width: 192,
          backgroundColor: DESKTOP_THEME.sidebarBg,
          borderRight: `1px solid ${DESKTOP_THEME.borderSubtle}`,
          padding: '10px 8px',
          fontFamily: FONT_SANS,
          fontSize: 11.8,
          flexShrink: 0,
        }}
      >
        <div
          style={{
            fontSize: 10.5,
            fontWeight: 700,
            color: DESKTOP_THEME.inkSubtle,
            padding: '0 6px 6px',
          }}
        >
          EXPLORER · PAYMENT-API
        </div>
        <div style={{padding: '4px 6px', fontWeight: 600, color: DESKTOP_THEME.inkSecondary}}>
          ▾ .gemini-tasks
        </div>
        <div style={{paddingLeft: 14, display: 'flex', flexDirection: 'column', gap: 3}}>
          <div
            style={{
              padding: '5px 8px',
              borderRadius: 6,
              backgroundColor: isDone ? 'rgba(22, 163, 74, 0.12)' : '#E8F0FE',
              color: isDone ? '#15803D' : '#1D4ED8',
              fontFamily: FONT_MONO,
              fontSize: 11.2,
              fontWeight: 650,
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
            }}
          >
            <span>fix-42.status.json</span>
            <span style={{fontSize: 9.5}}>{isDone ? 'DONE' : 'LIVE'}</span>
          </div>
          {frame >= 546 && (
            <div
              style={{
                padding: '5px 8px',
                borderRadius: 6,
                backgroundColor: 'rgba(15, 23, 42, 0.04)',
                color: DESKTOP_THEME.inkPrimary,
                fontFamily: FONT_MONO,
                fontSize: 11.2,
                fontWeight: 550,
                display: 'flex',
                justifyContent: 'space-between',
              }}
            >
              <span>fix-42.md</span>
              <span style={{color: '#16A34A', fontWeight: 700}}>NEW</span>
            </div>
          )}
          <div
            style={{
              padding: '5px 8px',
              color: DESKTOP_THEME.inkMuted,
              fontFamily: FONT_MONO,
              fontSize: 11.2,
            }}
          >
            docs-19.status.json
          </div>
        </div>

        <div
          style={{
            marginTop: 10,
            padding: '4px 6px',
            fontWeight: 600,
            color: DESKTOP_THEME.inkSecondary,
          }}
        >
          ▾ src/payment_api
        </div>
        <div
          style={{
            paddingLeft: 22,
            fontFamily: FONT_MONO,
            fontSize: 11.2,
            color: DESKTOP_THEME.inkSecondary,
          }}
        >
          retry.py <span style={{color: '#D97706', fontSize: 10}}>M</span>
        </div>
      </div>

      {/* Right Split Editor: Top status.json + Bottom fix-42.md report */}
      <div style={{flex: 1, display: 'flex', flexDirection: 'column'}}>
        {/* Tab Bar */}
        <div
          style={{
            height: 29,
            display: 'flex',
            alignItems: 'center',
            padding: '0 12px',
            gap: 14,
            backgroundColor: '#F8FAFC',
            borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
            fontFamily: FONT_MONO,
            fontSize: 11.5,
          }}
        >
          <span style={{fontWeight: 650, color: DESKTOP_THEME.inkPrimary}}>
            .gemini-tasks/fix-42.status.json
          </span>
          <span
            style={{
              marginLeft: 'auto',
              fontSize: 10.5,
              padding: '1px 7px',
              borderRadius: 999,
              backgroundColor: isDone ? DESKTOP_THEME.greenSoft : DESKTOP_THEME.blueSoft,
              color: isDone ? '#15803D' : '#1D4ED8',
              fontWeight: 650,
            }}
          >
            {isDone ? 'state: done ✓' : 'auto-refresh'}
          </span>
        </div>

        {/* JSON Editor Lines with Gutter & Flash Highlight */}
        <div
          style={{
            padding: '12px 16px',
            fontFamily: FONT_MONO,
            fontSize: 12.6,
            lineHeight: '22px',
            borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
          }}
        >
          {[
            {ln: 1, content: <span style={{color: '#64748B'}}>{'{'}</span>, hl: false},
            {
              ln: 2,
              content: (
                <>
                  {'  '}
                  <span style={{color: '#0F172A'}}>&quot;id&quot;</span>:{' '}
                  <span style={{color: '#2563EB'}}>&quot;fix-42&quot;</span>,
                </>
              ),
              hl: false,
            },
            {
              ln: 3,
              content: (
                <>
                  {'  '}
                  <span style={{color: '#0F172A'}}>&quot;state&quot;</span>:{' '}
                  <span
                    style={{
                      color: isDone ? '#15803D' : '#2563EB',
                      fontWeight: 700,
                    }}
                  >
                    {stateValue}
                  </span>
                  ,
                </>
              ),
              hl: true,
            },
            {
              ln: 4,
              content: (
                <>
                  {'  '}
                  <span style={{color: '#0F172A'}}>{stepOrReportKey}</span>:{' '}
                  <span style={{color: isDone ? '#15803D' : '#0F766E', fontWeight: 600}}>
                    {stepOrReportVal}
                  </span>
                  ,
                </>
              ),
              hl: true,
            },
            {
              ln: 5,
              content: (
                <>
                  {'  '}
                  <span style={{color: '#0F172A'}}>&quot;updated&quot;</span>:{' '}
                  <span style={{color: '#64748B'}}>{updatedVal}</span>
                </>
              ),
              hl: false,
            },
            {ln: 6, content: <span style={{color: '#64748B'}}>{'}'}</span>, hl: false},
          ].map((row) => {
            const hlColor = isDone
              ? `rgba(22, 163, 74, ${(0.22 * pulse).toFixed(3)})`
              : `rgba(37, 99, 235, ${(0.18 * pulse).toFixed(3)})`;
            return (
              <div
                key={row.ln}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  borderRadius: 5,
                  padding: '0 6px',
                  backgroundColor: row.hl ? hlColor : 'transparent',
                  borderLeft: row.hl
                    ? `2.5px solid ${isDone ? '#16A34A' : '#2563EB'}`
                    : '2.5px solid transparent',
                }}
              >
                <span
                  style={{
                    width: 22,
                    color: '#94A3B8',
                    fontSize: 11,
                    userSelect: 'none',
                    flexShrink: 0,
                  }}
                >
                  {row.ln}
                </span>
                <span style={{whiteSpace: 'pre'}}>{row.content}</span>
              </div>
            );
          })}
        </div>

        {/* Bottom Compact Markdown Report Preview (fix-42.md) */}
        <div
          style={{
            flex: 1,
            padding: '10px 16px',
            backgroundColor: '#FAFBFD',
            fontFamily: FONT_MONO,
            fontSize: 11.5,
            lineHeight: 1.5,
            opacity: frame >= 546 ? safeInterpolate(frame, [546, 560], [0, 1]) : 0.35,
          }}
        >
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              color: DESKTOP_THEME.inkMuted,
              marginBottom: 4,
            }}
          >
            <span>.gemini-tasks/fix-42.md</span>
            {frame >= 560 && (
              <span style={{color: '#15803D', fontWeight: 700}}>STATUS: DONE</span>
            )}
          </div>
          <div style={{color: DESKTOP_THEME.inkSecondary}}>
            - Modified: src/payment_api/retry.py (+38 -9) · Verified: 14/14 pytest passed
          </div>
          <div style={{color: DESKTOP_THEME.inkSecondary}}>
            - Remaining for Orca: git push origin fix/42-retry-lock &amp; open GitHub PR
          </div>
        </div>
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 4. Orca Orchestrator Window Content (Woken by gemwatch Webhook)            */
/* -------------------------------------------------------------------------- */
export const OrcaWindowContent: React.FC<{frame: number}> = ({frame}) => {
  const steps = [
    {
      at: 876,
      label: 'Webhook received from gemwatch',
      meta: 'id="fix-42" · state="done" · 2.1s wake latency',
    },
    {
      at: 902,
      label: 'Verified .gemini-tasks/fix-42.md',
      meta: 'STATUS: DONE · 14/14 offline tests green',
    },
    {
      at: 932,
      label: 'git push origin fix/42-retry-lock',
      meta: 'Executed outside Gemini sandbox · 0 popups',
    },
    {
      at: 964,
      label: 'gh pr create --repo 37chengshan/payment-api',
      meta: 'Opened Pull Request #128',
    },
    {
      at: 992,
      label: 'gemtask ack fix-42',
      meta: 'Freed Carbon concurrency slot (1/4 active)',
    },
  ];

  return (
    <div
      style={{
        flex: 1,
        padding: '14px 18px',
        display: 'flex',
        flexDirection: 'column',
        gap: 10,
        backgroundColor: '#FFFFFF',
        fontSize: 12.5,
      }}
    >
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          paddingBottom: 9,
          borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
        }}
      >
        <div style={{display: 'flex', alignItems: 'center', gap: 8}}>
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              backgroundColor: '#16A34A',
              boxShadow: '0 0 0 3px rgba(22, 163, 74, 0.18)',
            }}
          />
          <span style={{fontWeight: 700, color: DESKTOP_THEME.inkPrimary}}>
            Webhook Wakeup · Task fix-42
          </span>
        </div>
        <span
          style={{
            fontFamily: FONT_MONO,
            fontSize: 11,
            padding: '3px 9px',
            borderRadius: 6,
            backgroundColor: frame >= 964 ? DESKTOP_THEME.greenSoft : DESKTOP_THEME.blueSoft,
            color: frame >= 964 ? '#15803D' : '#1D4ED8',
            fontWeight: 650,
          }}
        >
          {frame >= 964 ? 'Open PR #128 ↗' : 'Running pipeline...'}
        </span>
      </div>

      <div style={{display: 'flex', flexDirection: 'column', gap: 6}}>
        {steps.map((s, i) => {
          const visible = frame >= s.at;
          if (!visible) return null;
          const alpha = safeInterpolate(frame, [s.at, s.at + 8], [0, 1]);
          const done = frame >= s.at + 18;
          return (
            <div
              key={i}
              style={{
                opacity: alpha,
                padding: '7px 10px',
                borderRadius: 8,
                backgroundColor: done ? '#F8FAFC' : '#EFF6FF',
                border: `1px solid ${done ? DESKTOP_THEME.borderSubtle : DESKTOP_THEME.blueBorder}`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
              }}
            >
              <div style={{display: 'flex', alignItems: 'center', gap: 8}}>
                <span
                  style={{
                    color: done ? '#16A34A' : '#2563EB',
                    fontWeight: 800,
                    fontFamily: FONT_MONO,
                  }}
                >
                  {done ? '✓' : '●'}
                </span>
                <span style={{fontFamily: FONT_MONO, fontSize: 11.8, fontWeight: 600}}>
                  {s.label}
                </span>
              </div>
              <span style={{fontSize: 11, color: DESKTOP_THEME.inkMuted}}>{s.meta}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* 5. Safari / Arc Browser Window Content (GitHub Pull Request #128)          */
/* -------------------------------------------------------------------------- */
export const BrowserPrWindowContent: React.FC<{
  frame: number;
  checksGreenFrame?: number;
}> = ({frame, checksGreenFrame = 1118}) => {
  const checksGreen = frame >= checksGreenFrame;
  const spinnerAngle = (frame * 9) % 360;

  return (
    <div style={{flex: 1, display: 'flex', flexDirection: 'column', backgroundColor: '#FFFFFF'}}>
      {/* Clean Address Bar (No cluttered bookmark bar) */}
      <div
        style={{
          height: 34,
          padding: '0 14px',
          backgroundColor: '#F8FAFC',
          borderBottom: `1px solid ${DESKTOP_THEME.borderSubtle}`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <div
          style={{
            width: '68%',
            padding: '3px 12px',
            borderRadius: 7,
            backgroundColor: '#EEF2F6',
            fontFamily: FONT_MONO,
            fontSize: 11.5,
            color: DESKTOP_THEME.inkSecondary,
            textAlign: 'center',
          }}
        >
          🔒 github.com/37chengshan/payment-api/pull/128
        </div>
      </div>

      {/* GitHub PR Main Content */}
      <div style={{padding: '16px 22px', display: 'flex', flexDirection: 'column', gap: 12}}>
        {/* Repo Breadcrumb */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            fontSize: 12,
            color: DESKTOP_THEME.inkMuted,
          }}
        >
          <span>
            <strong style={{color: '#2563EB', fontWeight: 600}}>37chengshan</strong> /{' '}
            <strong style={{color: '#2563EB', fontWeight: 650}}>payment-api</strong>
          </span>
          <span style={{fontFamily: FONT_MONO, fontSize: 11.5, color: '#15803D', fontWeight: 650}}>
            +38 <span style={{color: '#DC2626'}}>−9</span> · 1 file changed
          </span>
        </div>

        {/* PR Title + #128 */}
        <div>
          <div
            style={{
              fontSize: 18,
              fontWeight: 700,
              color: DESKTOP_THEME.inkPrimary,
              letterSpacing: '-0.015em',
            }}
          >
            fix(retry): guard idempotency key with atomic CAS lock{' '}
            <span style={{color: DESKTOP_THEME.inkSubtle, fontWeight: 450}}>#128</span>
          </div>

          <div style={{marginTop: 7, display: 'flex', alignItems: 'center', gap: 8, fontSize: 12}}>
            <span
              style={{
                padding: '3px 10px',
                borderRadius: 999,
                backgroundColor: '#1F883D',
                color: '#FFFFFF',
                fontWeight: 650,
                fontSize: 11.5,
              }}
            >
              ● Open
            </span>
            <span style={{color: DESKTOP_THEME.inkSecondary}}>
              <strong>orca-bot</strong> wants to merge 1 commit into{' '}
              <code
                style={{
                  padding: '1px 6px',
                  borderRadius: 5,
                  backgroundColor: '#EFF6FF',
                  color: '#1D4ED8',
                  fontFamily: FONT_MONO,
                  fontSize: 11.2,
                }}
              >
                main
              </code>{' '}
              from{' '}
              <code
                style={{
                  padding: '1px 6px',
                  borderRadius: 5,
                  backgroundColor: '#EFF6FF',
                  color: '#1D4ED8',
                  fontFamily: FONT_MONO,
                  fontSize: 11.2,
                }}
              >
                fix/42-retry-lock
              </code>
            </span>
          </div>
        </div>

        {/* Automated Summary Box */}
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 8,
            border: `1px solid ${DESKTOP_THEME.borderSubtle}`,
            backgroundColor: '#FAFBFD',
            fontSize: 12,
            lineHeight: 1.48,
            color: DESKTOP_THEME.inkSecondary,
          }}
        >
          <div style={{fontWeight: 650, color: DESKTOP_THEME.inkPrimary, marginBottom: 3}}>
            Automated via gemini-carbon-kit (Task ID: fix-42)
          </div>
          <div>
            Replaced non-atomic token lookup in <code style={{fontFamily: FONT_MONO}}>retry.py</code>{' '}
            with compare-and-swap lock; verified offline via{' '}
            <code style={{fontFamily: FONT_MONO}}>pytest (14/14 passed)</code>.
          </div>
        </div>

        {/* GitHub Checks Box (Spinner -> Green Check) */}
        <div
          style={{
            padding: '11px 14px',
            borderRadius: 8,
            border: `1px solid ${
              checksGreen ? 'rgba(22, 163, 74, 0.35)' : DESKTOP_THEME.borderStrong
            }`,
            backgroundColor: checksGreen ? 'rgba(236, 253, 245, 0.72)' : '#FFFFFF',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <div style={{display: 'flex', alignItems: 'center', gap: 10}}>
            {checksGreen ? (
              <div
                style={{
                  width: 24,
                  height: 24,
                  borderRadius: '50%',
                  backgroundColor: '#1F883D',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <svg width={14} height={14} viewBox="0 0 20 20" fill="none">
                  <path
                    d="M4.5 10.5L8.2 14.2L15.5 6.2"
                    stroke="#FFFFFF"
                    strokeWidth={2.4}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </div>
            ) : (
              <svg
                width={24}
                height={24}
                viewBox="0 0 24 24"
                style={{transform: `rotate(${spinnerAngle}deg)`}}
              >
                <circle cx={12} cy={12} r={9} fill="none" stroke="#FEF3C7" strokeWidth={3} />
                <circle
                  cx={12}
                  cy={12}
                  r={9}
                  fill="none"
                  stroke="#D97706"
                  strokeWidth={3}
                  strokeDasharray="28 36"
                  strokeLinecap="round"
                />
              </svg>
            )}
            <div>
              <div
                style={{
                  fontSize: 12.8,
                  fontWeight: 700,
                  color: checksGreen ? '#14532D' : DESKTOP_THEME.inkPrimary,
                }}
              >
                {checksGreen
                  ? 'All checks have passed'
                  : 'Checks running on fix/42-retry-lock...'}
              </div>
              <div style={{fontSize: 11.2, color: DESKTOP_THEME.inkMuted}}>
                {checksGreen
                  ? '14 successful checks · CI / unit-tests / lint (8.4s)'
                  : 'Running pytest & typecheck matrix...'}
              </div>
            </div>
          </div>

          <div
            style={{
              padding: '5px 12px',
              borderRadius: 6,
              backgroundColor: checksGreen ? '#1F883D' : '#E2E8F0',
              color: checksGreen ? '#FFFFFF' : '#64748B',
              fontSize: 12,
              fontWeight: 650,
            }}
          >
            Merge pull request
          </div>
        </div>
      </div>
    </div>
  );
};
