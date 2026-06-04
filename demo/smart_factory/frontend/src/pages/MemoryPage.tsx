import { useEffect, useState } from "react";
import { api, type MemoryData, type MemoryDocument, type MemorySearchResult } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  Brain,
  RefreshCw,
  Search,
  Trash2,
  Database,
  BookOpen,
  MessageSquare,
  X,
} from "lucide-react";

const TYPE_LABELS: Record<string, { label: string; color: string; icon: typeof Brain }> = {
  domain: { label: "Domain Knowledge", color: "text-blue-700 bg-blue-50 border-blue-200", icon: BookOpen },
  conversation: { label: "Conversation", color: "text-emerald-700 bg-emerald-50 border-emerald-200", icon: MessageSquare },
  unknown: { label: "Other", color: "text-slate-700 bg-slate-50 border-slate-200", icon: Database },
};

function typeBadge(type: string) {
  const t = TYPE_LABELS[type] ?? TYPE_LABELS.unknown;
  const Icon = t.icon;
  return (
    <span className={cn("inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium border", t.color)}>
      <Icon className="h-3 w-3" />
      {t.label}
    </span>
  );
}

export default function MemoryPage() {
  const [data, setData] = useState<MemoryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<MemorySearchResult[] | null>(null);
  const [searching, setSearching] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    try {
      setData(await api.getMemory());
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleSearch = async () => {
    if (!searchQuery.trim()) {
      setSearchResults(null);
      return;
    }
    setSearching(true);
    try {
      const res = await api.searchMemory(searchQuery.trim());
      setSearchResults(res.results);
    } catch {
      // ignore
    } finally {
      setSearching(false);
    }
  };

  const clearSearch = () => {
    setSearchQuery("");
    setSearchResults(null);
  };

  const handleDelete = async (docId: string) => {
    try {
      await api.deleteMemory(docId);
      // Remove from local state immediately
      if (data) {
        const doc = data.documents.find((d) => d.id === docId);
        const docType = doc?.metadata?.type ?? "unknown";
        setData({
          ...data,
          total: data.total - 1,
          by_type: {
            ...data.by_type,
            [docType]: Math.max((data.by_type[docType] ?? 1) - 1, 0),
          },
          documents: data.documents.filter((d) => d.id !== docId),
        });
      }
      if (searchResults) {
        setSearchResults(searchResults.filter((r) => r.id !== docId));
      }
    } catch {
      // ignore
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <RefreshCw className="h-6 w-6 animate-spin text-slate-400" />
      </div>
    );
  }

  const documents = data?.documents ?? [];
  const displayDocs: (MemoryDocument | MemorySearchResult)[] = searchResults ?? documents;

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-slate-900">Long-Term Memory</h2>
        <button
          onClick={fetchData}
          className="flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 transition-colors"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* Stats */}
      {data && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4">
            <div className="text-xs text-slate-500">Total Documents</div>
            <div className="text-2xl font-bold text-slate-900 mt-1">{data.total}</div>
          </div>
          {Object.entries(data.by_type).map(([type, count]) => {
            const t = TYPE_LABELS[type] ?? TYPE_LABELS.unknown;
            return (
              <div key={type} className="bg-white rounded-xl border border-slate-200 p-4">
                <div className="text-xs text-slate-500">{t.label}</div>
                <div className="text-2xl font-bold text-slate-900 mt-1">{count}</div>
              </div>
            );
          })}
        </div>
      )}

      {/* Search bar */}
      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            placeholder="Semantic search over memory..."
            className="w-full pl-9 pr-9 py-2 text-sm bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          />
          {searchQuery && (
            <button
              onClick={clearSearch}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
        <button
          onClick={handleSearch}
          disabled={searching || !searchQuery.trim()}
          className="flex items-center gap-1.5 px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
        >
          {searching ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
          Search
        </button>
      </div>

      {/* Search results indicator */}
      {searchResults !== null && (
        <div className="flex items-center justify-between text-sm text-slate-600">
          <span>
            Found <strong>{searchResults.length}</strong> result{searchResults.length !== 1 && "s"} for &ldquo;{searchQuery}&rdquo;
          </span>
          <button onClick={clearSearch} className="text-blue-600 hover:underline text-sm">
            Clear search
          </button>
        </div>
      )}

      {/* Document list */}
      {displayDocs.length > 0 ? (
        <div className="space-y-3">
          {displayDocs.map((doc) => {
            const isSearch = "distance" in doc;
            return (
              <div
                key={doc.id}
                className="bg-white rounded-xl border border-slate-200 p-4 space-y-2"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2 flex-wrap">
                    {typeBadge(doc.metadata?.type ?? "unknown")}
                    {doc.metadata?.category && (
                      <span className="text-xs text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
                        {doc.metadata.category}
                      </span>
                    )}
                    {doc.metadata?.machine_id && (
                      <span className="text-xs text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
                        {doc.metadata.machine_id}
                      </span>
                    )}
                    {isSearch && (doc as MemorySearchResult).distance != null && (
                      <span className="text-xs text-purple-600 bg-purple-50 px-2 py-0.5 rounded-full border border-purple-200">
                        similarity: {(1 - ((doc as MemorySearchResult).distance ?? 0)).toFixed(3)}
                      </span>
                    )}
                  </div>
                  <button
                    onClick={() => handleDelete(doc.id)}
                    className="p-1 text-slate-400 hover:text-red-500 transition-colors shrink-0"
                    title="Delete document"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                <p className="text-sm text-slate-700 leading-relaxed">{doc.document}</p>
                <div className="text-xs text-slate-400 font-mono truncate">ID: {doc.id}</div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="text-center py-12 text-slate-500">
          <Brain className="h-8 w-8 mx-auto text-slate-300 mb-2" />
          <p className="text-sm">
            {searchResults !== null ? "No matching memories found." : "No documents in long-term memory."}
          </p>
        </div>
      )}
    </div>
  );
}
