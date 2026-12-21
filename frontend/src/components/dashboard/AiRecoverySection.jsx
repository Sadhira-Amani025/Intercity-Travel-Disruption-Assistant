import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  Loader2,
  RotateCcw,
  Send,
  Sparkles,
} from 'lucide-react';
import {
  fetchAssistantSession,
  resetAssistantSession,
  submitAssistantChat,
} from '../../services/searchHistoryService';
import { formatSystemTime } from '../../utils/dateFormat';
import aiAssistantImg from '../../assets/ai-assistant.jpg';
import './AiRecoverySection.css';

function formatMessageTime(iso) {
  return formatSystemTime(iso);
}

function feasibilityPillClass(classification = '') {
  const c = classification.toUpperCase();
  if (c === 'FEASIBLE') return 'status-resolved';
  if (c === 'NOT FEASIBLE') return 'status-cancelled';
  return 'status-saved';
}

function parseTableCells(line) {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim());
}

function isMarkdownDivider(line) {
  const trimmed = line.trim();
  if (!trimmed.includes('|')) return false;
  return /^\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?$/.test(trimmed);
}

function renderChatContent(content = '') {
  const lines = String(content).split('\n');
  const blocks = [];
  let textBuf = [];
  let i = 0;

  const flushText = () => {
    if (textBuf.length > 0) {
      const joined = textBuf.join('\n').trim();
      if (joined) {
        blocks.push({ type: 'text', value: joined });
      }
      textBuf = [];
    }
  };

  while (i < lines.length) {
    if (
      lines[i].trim().startsWith('|') &&
      i + 1 < lines.length &&
      isMarkdownDivider(lines[i + 1])
    ) {
      flushText();
      const headers = parseTableCells(lines[i]);
      i += 2;
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(parseTableCells(lines[i]));
        i += 1;
      }
      blocks.push({ type: 'table', headers, rows });
    } else {
      textBuf.push(lines[i]);
      i += 1;
    }
  }
  flushText();

  if (blocks.length === 0) return null;

  return (
    <div className="ai-msg-content-blocks">
      {blocks.map((block, bIdx) => {
        if (block.type === 'table') {
          return (
            <div key={`tbl-${bIdx}`} className="ai-compare-table-wrap">
              <table className="ai-compare-table">
                <thead>
                  <tr>
                    {block.headers.map((h, hIdx) => (
                      <th key={`th-${hIdx}`}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {block.rows.map((row, rIdx) => (
                    <tr key={`tr-${rIdx}`}>
                      {row.map((cell, cIdx) => (
                        <td key={`td-${cIdx}`}>{cell}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        return (
          <div key={`txt-${bIdx}`} className="ai-msg-text">
            {block.value}
          </div>
        );
      })}
    </div>
  );
}

export default function AiRecoverySection({
  pendingRouteRequest = null,
  onConsumePendingRoute,
  returnTabLabel = null,
  onBackToCards = null,
  onClearReturn = null,
}) {
  const [sessionContext, setSessionContext] = useState(null);
  const [chatMessages, setChatMessages] = useState([]);
  const [loadingSession, setLoadingSession] = useState(true);
  const [chatInput, setChatInput] = useState('');
  const [chatLoading, setChatLoading] = useState(false);
  const [focusMsgId, setFocusMsgId] = useState(null);
  const [error, setError] = useState('');

  const messagesContainerRef = useRef(null);
  const msgRefs = useRef({});
  const typingRef = useRef(null);
  const lastHandledRequestRef = useRef(null);

  const loadSession = useCallback(async () => {
    setError('');
    setLoadingSession(true);
    try {
      const sessionState = await fetchAssistantSession(null);
      setSessionContext(sessionState.context);
      setChatMessages(sessionState.messages || []);
    } catch (err) {
      setError(err.message || 'Unable to load AI Recovery Assistant session.');
    } finally {
      setLoadingSession(false);
    }
  }, []);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  const scrollToChatElement = useCallback((el) => {
    if (!el) return;
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        const navHeight = document.querySelector('.navbar')?.offsetHeight || 72;
        const anchorEl = document.getElementById('dashboard-tabs-anchor');
        const tabsEl = document.querySelector('.dashboard-tabs');
        const chatHeaderEl = document.querySelector('.ai-chat-header');
        const headerBottom =
          chatHeaderEl?.getBoundingClientRect().bottom ||
          tabsEl?.getBoundingClientRect().bottom ||
          navHeight + 140;
        const topRefEl = anchorEl || tabsEl;
        const tabsTop = topRefEl
          ? topRefEl.getBoundingClientRect().top + window.scrollY - navHeight - 12
          : 0;
        const targetTop =
          el.getBoundingClientRect().top + window.scrollY - headerBottom - 16;
        window.scrollTo({
          top: Math.max(0, tabsTop, targetTop),
          behavior: 'smooth',
        });
      });
    });
  }, []);

  useEffect(() => {
    if (chatLoading && typingRef.current) {
      scrollToChatElement(typingRef.current);
    }
  }, [chatLoading, scrollToChatElement]);

  useEffect(() => {
    if (!focusMsgId) return;
    const el = msgRefs.current[focusMsgId];
    if (el) {
      scrollToChatElement(el);
      setFocusMsgId(null);
    }
  }, [focusMsgId, chatMessages, scrollToChatElement]);

  const sendMessage = useCallback(
    async ({ text, routeId = null, routeContext = null }) => {
      const trimmed = (text || '').trim();
      if (!trimmed) return;

      setError('');
      setChatLoading(true);

      const optimisticUserMsg = {
        id: `temp-${Date.now()}`,
        role: 'user',
        content: trimmed,
        created_at: new Date().toISOString(),
      };
      setChatMessages((prev) => [...prev, optimisticUserMsg]);

      try {
        const resp = await submitAssistantChat({
          searchId: null,
          message: trimmed,
          routeId,
          routeContext,
        });
        setSessionContext(resp.context);
        setChatMessages((prev) => [
          ...prev.filter((m) => m.id !== optimisticUserMsg.id),
          resp.user_message,
          resp.assistant_message,
        ]);
        if (resp.assistant_message?.id) {
          setFocusMsgId(resp.assistant_message.id);
        }
      } catch (err) {
        setChatMessages((prev) => prev.filter((m) => m.id !== optimisticUserMsg.id));
        setError(err.message || 'AI Assistant could not process your request.');
      } finally {
        setChatLoading(false);
      }
    },
    []
  );

  // Automatically explain a route option when redirected from any card's top-right AI icon
  useEffect(() => {
    if (loadingSession || !pendingRouteRequest?.route) return;
    if (lastHandledRequestRef.current === pendingRouteRequest.requestedAt) return;
    lastHandledRequestRef.current = pendingRouteRequest.requestedAt;

    const route = pendingRouteRequest.route;
    const svc =
      route.service_name_or_number || route.service_name || route.transport_mode || 'this option';
    const rid =
      route.route_id ||
      (route.id ? `hist-${route.id}` : null) ||
      svc;

    if (onConsumePendingRoute) {
      onConsumePendingRoute();
    }

    sendMessage({
      text: `Explain "${svc}" in simple natural language.`,
      routeId: rid,
      routeContext: route,
    });
  }, [loadingSession, pendingRouteRequest, onConsumePendingRoute, sendMessage]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!chatInput.trim() || chatLoading || loadingSession) return;
    const text = chatInput;
    setChatInput('');
    sendMessage({ text });
  };

  const handleResetChat = async () => {
    setError('');
    setChatInput('');
    if (onConsumePendingRoute) {
      onConsumePendingRoute();
    }
    if (onClearReturn) {
      onClearReturn();
    }
    try {
      const fresh = await resetAssistantSession(null);
      setSessionContext(fresh.context);
      setChatMessages(fresh.messages || []);
    } catch (err) {
      setError(err.message || 'Unable to reset conversation.');
    }
  };

  const hasActiveCorridor = Boolean(sessionContext?.source && sessionContext?.destination);

  return (
    <section className="ai-assistant-section" aria-label="AI Recovery Assistant">
      {error && (
        <div className="alert alert-error" role="alert" style={{ marginBottom: '14px' }}>
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      <div className="ai-chat-shell">
        <header className="ai-chat-header">
          <div className="ai-chat-identity">
            <div className="ai-chat-brand-icon" aria-hidden="true">
              <Sparkles size={20} />
            </div>
            <div className="ai-chat-title-row">
              <h2>AI Recovery Assistant</h2>
              <span className="ai-status-badge">
                <span className="ai-status-dot" aria-hidden="true" />
                {hasActiveCorridor
                  ? `${sessionContext.source} → ${sessionContext.destination}`
                  : 'Ready'}
              </span>
            </div>
          </div>

          <div className="ai-chat-header-actions">
            {onBackToCards && (
              <button
                type="button"
                className="ai-header-btn ai-header-btn-accent"
                onClick={onBackToCards}
              >
                <ArrowLeft size={14} />
                <span>Back to {returnTabLabel || 'Cards'}</span>
              </button>
            )}
            <button
              type="button"
              className="ai-header-btn"
              onClick={handleResetChat}
              disabled={loadingSession || chatLoading}
            >
              <RotateCcw size={14} />
              <span>Clear Chat</span>
            </button>
          </div>
        </header>

        {/* Conversation Area / Centered AI Image In Between */}
        <div
          ref={messagesContainerRef}
          className="ai-chat-messages"
          aria-live="polite"
        >
          {loadingSession && chatMessages.length === 0 ? (
            <div className="ai-loading-state">
              <Loader2 size={18} className="spin-icon" color="#1d6feb" />
              <span>Loading conversation...</span>
            </div>
          ) : chatMessages.length === 0 && !chatLoading ? (
            <div className="ai-empty-image-wrap">
              <img
                src={aiAssistantImg}
                alt="TravelAssist AI Recovery Assistant"
                className="ai-center-image"
              />
            </div>
          ) : (
            chatMessages.map((msg) => {
              const isUser = msg.role === 'user';
              return (
                <div
                  key={msg.id}
                  ref={(el) => {
                    if (el) msgRefs.current[msg.id] = el;
                  }}
                  className={`ai-msg-row ${msg.role}`}
                >
                  <div className="ai-msg-bubble">
                    <div className="ai-msg-top">
                      <div className="ai-msg-meta">
                        <span className="ai-msg-sender">
                          {isUser ? 'You' : 'AI Recovery Assistant'}
                        </span>
                        {msg.created_at && (
                          <span className="ai-msg-time">{formatMessageTime(msg.created_at)}</span>
                        )}
                        {!isUser && msg.feasibility_classification && (
                          <span
                            className={`status-pill ${feasibilityPillClass(
                              msg.feasibility_classification
                            )}`}
                            style={{ fontSize: '0.66rem', padding: '1px 7px' }}
                          >
                            {msg.feasibility_classification}
                          </span>
                        )}
                      </div>
                    </div>

                    {renderChatContent(msg.content)}
                  </div>
                </div>
              );
            })
          )}

          {chatLoading && (
            <div ref={typingRef} className="ai-msg-row assistant">
              <div className="ai-msg-bubble ai-typing-bubble">
                <div className="ai-typing-dots" aria-hidden="true">
                  <span />
                  <span />
                  <span />
                </div>
                <span className="ai-typing-label">
                  Preparing your explanation in plain English...
                </span>
              </div>
            </div>
          )}
        </div>

        {/* Composer */}
        <form className="ai-chat-composer" onSubmit={handleSubmit}>
          <div className="ai-composer-box">
            <Sparkles size={17} className="ai-composer-icon" aria-hidden="true" />
            <input
              type="text"
              className="ai-composer-input"
              placeholder="Ask e.g. 'Explain option 1', 'Compare option 1 and 2', or 'Find alternatives from Hyderabad to Warangal'..."
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              disabled={chatLoading || loadingSession}
            />
            <button
              type="submit"
              className="ai-send-btn"
              disabled={chatLoading || loadingSession || !chatInput.trim()}
            >
              {chatLoading ? (
                <Loader2 size={16} className="spin-icon" />
              ) : (
                <Send size={16} />
              )}
              <span>{chatLoading ? 'Thinking...' : 'Send'}</span>
            </button>
          </div>
        </form>
      </div>
    </section>
  );
}
