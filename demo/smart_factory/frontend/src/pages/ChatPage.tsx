import { useEffect, useRef, useState, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { api, type ChatMessage } from "@/lib/api";
import { cn, generateThreadId } from "@/lib/utils";
import {
  Send,
  Plus,
  History,
  Bot,
  User,
  Loader2,
} from "lucide-react";

interface DisplayMessage {
  role: "user" | "assistant";
  content: string;
}

/** Prefixes used by the internal approval-resume prompt — these should
 *  never be shown to the end-user in the chat window. */
const INTERNAL_MSG_PREFIXES = [
  "The human operator has APPROVED",
  "The human operator has REJECTED",
];

function toDisplayMessages(messages: ChatMessage[]): DisplayMessage[] {
  const result: DisplayMessage[] = [];
  for (const m of messages) {
    if (!m.content) continue;
    // Skip internal approval-resume prompts injected by the agent
    if (
      (m.role === "human" || m.role === "user") &&
      INTERNAL_MSG_PREFIXES.some((p) => m.content.startsWith(p))
    ) {
      continue;
    }
    if (m.role === "human" || m.role === "user") {
      result.push({ role: "user", content: m.content });
    } else if (m.role === "ai" || m.role === "assistant") {
      result.push({ role: "assistant", content: m.content });
    }
    // skip system, tool messages
  }
  return result;
}

const QUICK_PROMPTS = [
  "What is the current status of all machines?",
  "Are there any anomalies right now?",
  "Which machines need maintenance?",
  "Give me a full factory health report.",
];

export default function ChatPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [threadId, setThreadId] = useState(() => {
    return searchParams.get("thread") || generateThreadId();
  });
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [threads, setThreads] = useState<string[]>([]);
  const initialLoadDone = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  // Load threads list
  useEffect(() => {
    api.getThreads().then((d) => setThreads(d.threads)).catch(() => {});
  }, []);

  // If a thread param was passed (e.g. from Approvals), load its history
  useEffect(() => {
    const paramThread = searchParams.get("thread");
    if (paramThread && !initialLoadDone.current) {
      initialLoadDone.current = true;
      api.getThreadHistory(paramThread)
        .then((data) => {
          setThreadId(paramThread);
          setMessages(toDisplayMessages(data.messages));
          // Clear the search param so refreshing doesn't re-trigger
          setSearchParams({}, { replace: true });
        })
        .catch(() => {});
    }
  }, [searchParams, setSearchParams]);

  const sendMessage = useCallback(
    async (text: string) => {
      if (!text.trim() || sending) return;
      const userMsg: DisplayMessage = { role: "user", content: text.trim() };
      setMessages((prev) => [...prev, userMsg]);
      setInput("");
      setSending(true);

      try {
        const resp = await api.chat(text.trim(), threadId);
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: resp.response },
        ]);
        // Refresh threads list (new thread may have been created)
        api.getThreads().then((d) => setThreads(d.threads)).catch(() => {});
      } catch (err) {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            content: `Error: ${err instanceof Error ? err.message : "Unknown error"}`,
          },
        ]);
      } finally {
        setSending(false);
      }
    },
    [threadId, sending]
  );

  const loadThread = async (tid: string) => {
    try {
      const data = await api.getThreadHistory(tid);
      setMessages(toDisplayMessages(data.messages));
      setThreadId(tid);
    } catch {
      // ignore
    }
  };

  const newChat = () => {
    setThreadId(generateThreadId());
    setMessages([]);
  };

  const otherThreads = threads.filter((t) => t !== threadId);

  return (
    <div className="flex h-full">
      {/* Sessions sidebar — always visible */}
      <div className="w-64 shrink-0 border-r border-slate-200 bg-white flex flex-col">
        <div className="p-3 border-b border-slate-200">
          <button
            onClick={newChat}
            className="flex items-center gap-2 w-full px-3 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 transition-colors"
          >
            <Plus className="h-4 w-4" />
            New Chat
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
          {/* Current session */}
          <div className="px-3 py-2 bg-blue-50 rounded-lg text-sm">
            <div className="font-medium text-blue-700 truncate">{threadId}</div>
            <div className="text-xs text-blue-500">Current session</div>
          </div>

          {otherThreads.length > 0 && (
            <div className="pt-2">
              <div className="px-3 py-1 text-xs font-medium text-slate-400 uppercase">
                Past Sessions
              </div>
              {otherThreads.map((tid) => (
                <button
                  key={tid}
                  onClick={() => loadThread(tid)}
                  className="flex items-center gap-2 w-full px-3 py-2 text-sm text-slate-600 rounded-lg hover:bg-slate-100 transition-colors text-left"
                >
                  <History className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                  <span className="truncate">{tid}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Chat area */}
      <div className="flex-1 flex flex-col">
        {/* Header */}
        <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-200 bg-white">
          <div className="flex-1 min-w-0">
            <h2 className="text-sm font-semibold text-slate-900">Agent Chat</h2>
            <p className="text-xs text-slate-500 truncate">Thread: {threadId}</p>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full text-center space-y-4">
              <Bot className="h-12 w-12 text-slate-300" />
              <div>
                <p className="text-sm font-medium text-slate-500">
                  Start a conversation with the Factory Agent
                </p>
                <p className="text-xs text-slate-400 mt-1">
                  Ask about machine status, anomalies, or maintenance
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2 max-w-md">
                {QUICK_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    onClick={() => sendMessage(prompt)}
                    className="text-left text-xs p-2.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-white hover:border-slate-300 transition-colors"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, i) => (
            <div
              key={i}
              className={cn(
                "flex gap-3 max-w-3xl",
                msg.role === "user" ? "ml-auto flex-row-reverse" : ""
              )}
            >
              <div
                className={cn(
                  "shrink-0 h-7 w-7 rounded-full flex items-center justify-center",
                  msg.role === "user"
                    ? "bg-blue-600 text-white"
                    : "bg-slate-200 text-slate-600"
                )}
              >
                {msg.role === "user" ? (
                  <User className="h-3.5 w-3.5" />
                ) : (
                  <Bot className="h-3.5 w-3.5" />
                )}
              </div>
              <div
                className={cn(
                  "rounded-xl px-4 py-2.5 text-sm leading-relaxed max-w-[80%]",
                  msg.role === "user"
                    ? "bg-blue-600 text-white"
                    : "bg-white border border-slate-200 text-slate-700"
                )}
              >
                <div className="whitespace-pre-wrap">{msg.content}</div>
              </div>
            </div>
          ))}

          {sending && (
            <div className="flex gap-3">
              <div className="shrink-0 h-7 w-7 rounded-full bg-slate-200 text-slate-600 flex items-center justify-center">
                <Bot className="h-3.5 w-3.5" />
              </div>
              <div className="bg-white border border-slate-200 rounded-xl px-4 py-2.5">
                <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input */}
        <div className="border-t border-slate-200 bg-white p-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex gap-2"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask the factory agent anything..."
              disabled={sending}
              className="flex-1 px-4 py-2.5 text-sm border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="px-4 py-2.5 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:hover:bg-blue-600 transition-colors"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
