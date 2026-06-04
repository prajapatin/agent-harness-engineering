import { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { api, subscribeSSE, type ApprovalRequest, type SSEEvent } from "@/lib/api";
import {
  ShieldCheck,
  RefreshCw,
  CheckCircle,
  XCircle,
  Loader2,
  MessageSquare,
} from "lucide-react";

export default function ApprovalsPage() {
  const [pending, setPending] = useState<ApprovalRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{
    type: "success" | "error";
    message: string;
    threadId?: string | null;
  } | null>(null);
  const navigate = useNavigate();

  const fetchData = useCallback(async () => {
    try {
      const data = await api.getApprovals();
      setPending(data.pending);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // Listen for SSE events
  useEffect(() => {
    const unsub = subscribeSSE((event: SSEEvent) => {
      if (event.type === "agent_resumed") {
        setProcessingId(null);
        if (event.status === "completed") {
          setFeedback({
            type: "success",
            message: `Agent executed successfully: ${(event.response as string)?.slice(0, 150) ?? "Done"}...`,
            threadId: event.thread_id,
          });
        } else if (event.status === "error") {
          setFeedback({
            type: "error",
            message: `Agent error: ${event.error}`,
          });
        }
        fetchData();
      }
      if (event.type === "approval_required") {
        fetchData();
      }
    });
    return unsub;
  }, [fetchData]);

  const handleResolve = async (
    requestId: string,
    action: "approve" | "reject"
  ) => {
    setProcessingId(requestId);
    setFeedback(null);
    try {
      const result = await api.resolveApproval(
        requestId,
        action,
        action === "reject" ? "Rejected by operator" : undefined
      );
      if (!result.agent_resuming) {
        setProcessingId(null);
        setFeedback({
          type: action === "approve" ? "success" : "error",
          message:
            action === "approve"
              ? "Approved. More pending requests remain."
              : "Rejected.",
          threadId: result.thread_id,
        });
      }
      fetchData();
    } catch (err) {
      setProcessingId(null);
      setFeedback({
        type: "error",
        message: `Failed: ${err instanceof Error ? err.message : "Unknown error"}`,
      });
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <RefreshCw className="h-6 w-6 animate-spin text-slate-400" />
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">
          Pending Human Approvals
        </h2>
        <button
          onClick={fetchData}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Feedback banner */}
      {feedback && (
        <div
          className={`rounded-xl border p-4 flex items-start gap-3 ${
            feedback.type === "success"
              ? "bg-emerald-50 border-emerald-200"
              : "bg-red-50 border-red-200"
          }`}
        >
          {feedback.type === "success" ? (
            <CheckCircle className="h-5 w-5 text-emerald-600 shrink-0 mt-0.5" />
          ) : (
            <XCircle className="h-5 w-5 text-red-600 shrink-0 mt-0.5" />
          )}
          <div className="flex-1 min-w-0">
            <p
              className={`text-sm font-medium ${
                feedback.type === "success"
                  ? "text-emerald-800"
                  : "text-red-800"
              }`}
            >
              {feedback.message}
            </p>
            {feedback.threadId && (
              <button
                onClick={() => navigate(`/chat?thread=${encodeURIComponent(feedback.threadId!)}`)}
                className="mt-2 inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-blue-700 bg-blue-100 rounded-lg hover:bg-blue-200 transition-colors"
              >
                <MessageSquare className="h-3.5 w-3.5" />
                View in Chat
              </button>
            )}
          </div>
          <button
            onClick={() => setFeedback(null)}
            className="text-xs text-slate-400 hover:text-slate-600"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Processing indicator */}
      {processingId && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-4 flex items-center gap-3">
          <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
          <p className="text-sm text-blue-800 font-medium">
            Agent is executing the approved action...
          </p>
        </div>
      )}

      {/* Approval cards */}
      {pending.length > 0 ? (
        <div className="space-y-4">
          {pending.map((req) => (
            <div
              key={req.id}
              className="bg-white rounded-xl border border-slate-200 p-5 space-y-4"
            >
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Approval Required: {req.action_type}
                  </h3>
                  {req.thread_id && (
                    <p className="text-xs text-slate-500 mt-0.5">
                      From session: {req.thread_id}
                    </p>
                  )}
                </div>
                <span className="text-xs text-slate-400">{req.created_at}</span>
              </div>

              <p className="text-sm text-slate-700 whitespace-pre-wrap">
                {req.description}
              </p>

              {Object.keys(req.details).length > 0 && (
                <div className="bg-slate-50 rounded-lg p-3">
                  <pre className="text-xs text-slate-600 overflow-x-auto">
                    {JSON.stringify(req.details, null, 2)}
                  </pre>
                </div>
              )}

              <div className="flex gap-2">
                <button
                  onClick={() => handleResolve(req.id, "approve")}
                  disabled={!!processingId}
                  className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-emerald-600 rounded-lg hover:bg-emerald-700 disabled:opacity-50 transition-colors"
                >
                  <CheckCircle className="h-4 w-4" />
                  Approve
                </button>
                <button
                  onClick={() => handleResolve(req.id, "reject")}
                  disabled={!!processingId}
                  className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 disabled:opacity-50 transition-colors"
                >
                  <XCircle className="h-4 w-4" />
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="text-center py-12 text-slate-500">
          <ShieldCheck className="h-8 w-8 mx-auto text-slate-300 mb-2" />
          <p className="text-sm">No pending approval requests.</p>
        </div>
      )}
    </div>
  );
}
