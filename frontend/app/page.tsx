'use client';

import { useState, useRef, useEffect, useCallback } from 'react';
import { 
  Send, Loader2, Database, Sparkles, Copy, Download, Check, TrendingUp, 
  Clock, Package, Users, History, BarChart3, FlaskConical, Trophy, X, 
  RefreshCw, Zap, Play, Square, ChevronRight, AlertCircle, CheckCircle2,
  XCircle, Settings, Cpu, HardDrive, Activity
} from 'lucide-react';

// ═══════════════════════════════════════════════════════════════════════════════
// TYPES
// ═══════════════════════════════════════════════════════════════════════════════

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sql?: string;
  results?: Record<string, unknown>[];
  naturalResponse?: string;
  error?: string;
  executionTime?: number;
  timestamp: Date;
  queryType?: string;
}

interface QueryResponse {
  success: boolean;
  sql?: string;
  results: Record<string, unknown>[];
  natural_response?: string;
  row_count: number;
  execution_time_ms: number;
  error?: string;
  query_type?: string;
  conversation_id?: number;
}

interface DataOverview {
  total_transactions: number;
  total_revenue: string;
  unique_products: number;
  unique_waiters: number;
  top_product: { name: string; quantity: number };
  busiest_day: { day: string; transactions: number };
  date_range: { start: string; end: string };
}

interface SuggestionCategory {
  category: string;
  queries: string[];
}

interface HistoryItem {
  id?: number;
  role: string;
  content: string;
  sql_query?: string;
  results?: Record<string, unknown>[];
  natural_response?: string;
  error?: string;
  execution_time_ms?: number;
  query_type?: string;
  created_at?: string;
}

interface ConversationItem {
  conversation_id: number;
  created_at: string;
  last_message_at: string | null;
  message_count: number;
  last_message: string | null;
}

interface ModelInfo {
  model_key: string;
  model_id: string;
  name: string;
  size: string;
  size_gb: number;
  description: string;
  category: string;
  recommended_for: string;
  downloaded: boolean;
  downloading: boolean;
  download_progress: number;
  download_error: string | null;
  is_active: boolean;
}

interface TestCase {
  id: string;
  question: string;
  expected_sql_patterns: string[];
  expected_row_count?: number;
  category: string;
  difficulty: string;
  description: string;
}

interface TestResult {
  test_id: string;
  question: string;
  category: string;
  difficulty: string;
  status: 'pending' | 'running' | 'passed' | 'failed' | 'error';
  generated_sql: string | null;
  expected_patterns: string[];
  patterns_matched: string[];
  patterns_missing: string[];
  execution_success: boolean;
  execution_error: string | null;
  row_count: number;
  expected_row_count: number | null;
  row_count_match: boolean;
  execution_time_ms: number;
}

interface EvaluationRun {
  run_id: string;
  model_name: string;
  model_key: string;
  started_at: string;
  completed_at: string | null;
  status: string;
  total_tests: number;
  completed_tests: number;
  passed_tests: number;
  failed_tests: number;
  error_tests: number;
  accuracy: number;
  sql_precision: number;
  execution_rate: number;
  avg_time_ms: number;
  by_category: Record<string, { total: number; passed: number; accuracy: number }>;
  by_difficulty: Record<string, { total: number; passed: number; accuracy: number }>;
  test_results?: TestResult[];
}

// ═══════════════════════════════════════════════════════════════════════════════
// MAIN COMPONENT
// ═══════════════════════════════════════════════════════════════════════════════

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [overview, setOverview] = useState<DataOverview | null>(null);
  const [suggestions, setSuggestions] = useState<SuggestionCategory[]>([]);
  const [copiedSql, setCopiedSql] = useState<string | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [showModelSelector, setShowModelSelector] = useState(false);
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<number | null>(null);
  
  // Evaluation state
  const [showEvaluation, setShowEvaluation] = useState(false);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [testCases, setTestCases] = useState<TestCase[]>([]);
  const [currentRun, setCurrentRun] = useState<EvaluationRun | null>(null);
  const [pastRuns, setPastRuns] = useState<EvaluationRun[]>([]);
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [evalPolling, setEvalPolling] = useState(false);
  const [modelLoading, setModelLoading] = useState<{ status: string; model_name?: string; progress?: number; message?: string } | null>(null);
  
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  // Load initial data
  useEffect(() => {
    fetch(`${API_URL}/api/overview`)
      .then(res => res.json())
      .then(data => setOverview(data))
      .catch(console.error);
    
    fetch(`${API_URL}/api/suggestions`)
      .then(res => res.json())
      .then(data => setSuggestions(data.suggestions || []))
      .catch(console.error);
    
    refreshConversations();
    loadModels();
    loadTestCases();
    loadPastRuns();

    // Ensure we have an active conversation id for multi-turn chats
    const storedConversationId = window.localStorage.getItem('activeConversationId');
    if (storedConversationId) {
      const parsed = Number(storedConversationId);
      if (!Number.isNaN(parsed)) setActiveConversationId(parsed);
    } else {
      createNewConversation();
    }
  }, [API_URL]);

  const refreshHistory = useCallback(() => {
    fetch(`${API_URL}/api/history?limit=10`)
      .then(res => res.json())
      .then(data => setHistory(data.history || []))
      .catch(console.error);
  }, [API_URL]);

  const refreshConversations = useCallback(() => {
    fetch(`${API_URL}/api/conversations?limit=20`)
      .then(res => res.json())
      .then(data => setConversations(data.conversations || []))
      .catch(console.error);
  }, [API_URL]);

  const createNewConversation = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/conversations/new`, { method: 'POST' });
      const data = (await res.json()) as { conversation_id: number };
      setActiveConversationId(data.conversation_id);
      window.localStorage.setItem('activeConversationId', String(data.conversation_id));
      refreshConversations();
    } catch (e) {
      console.error(e);
    }
  }, [API_URL, refreshConversations]);

  const loadConversation = useCallback(async (conversationId: number) => {
    try {
      const res = await fetch(`${API_URL}/api/conversations/${conversationId}`);
      const data = (await res.json()) as { conversation_id: number; messages: HistoryItem[] };

      const mapped: Message[] = (data.messages || []).map((m) => ({
        id: `conv_${conversationId}_${m.id ?? Math.random().toString(16).slice(2)}`,
        role: (m.role === 'assistant' ? 'assistant' : 'user') as Message['role'],
        content: m.natural_response || m.content,
        sql: m.sql_query,
        results: m.results,
        naturalResponse: m.natural_response,
        error: m.error,
        executionTime: m.execution_time_ms,
        queryType: m.query_type,
        timestamp: new Date(m.created_at || Date.now()),
      }));

      setMessages(mapped);
      setActiveConversationId(conversationId);
      window.localStorage.setItem('activeConversationId', String(conversationId));
      setShowHistory(false);
    } catch (e) {
      console.error(e);
    }
  }, [API_URL]);

  const loadModels = useCallback(() => {
    fetch(`${API_URL}/api/models`)
      .then(res => res.json())
      .then(data => {
        const modelsList = data.models || [];
        // Ensure active model is marked
        if (data.active_model_key) {
          modelsList.forEach((m: ModelInfo) => {
            m.is_active = m.model_key === data.active_model_key;
          });
        }
        setModels(modelsList);
      })
      .catch(console.error);
  }, [API_URL]);

  const loadTestCases = useCallback(() => {
    fetch(`${API_URL}/api/evaluation/tests`)
      .then(res => res.json())
      .then(data => setTestCases(data.tests || []))
      .catch(console.error);
  }, [API_URL]);

  const loadPastRuns = useCallback(() => {
    fetch(`${API_URL}/api/evaluation/runs?limit=10`)
      .then(res => res.json())
      .then(data => setPastRuns(data.runs || []))
      .catch(console.error);
  }, [API_URL]);

  // Poll evaluation status
  useEffect(() => {
    if (!evalPolling) return;

    const interval = setInterval(async () => {
      try {
        const res = await fetch(`${API_URL}/api/evaluation/status`);
        const data = await res.json();
        
        if (data.running) {
          setCurrentRun(prev => ({
            ...prev,
            ...data,
            test_results: data.recent_tests
          } as EvaluationRun));
        } else {
          setEvalPolling(false);
          setIsEvaluating(false);
          loadPastRuns();
          
          if (data.run_id) {
            // Load full run details
            const runRes = await fetch(`${API_URL}/api/evaluation/runs/${data.run_id}`);
            const runData = await runRes.json();
            setCurrentRun(runData);
          }
        }
      } catch (e) {
        console.error('Poll error:', e);
      }
    }, 2000);

    return () => clearInterval(interval);
  }, [evalPolling, API_URL, loadPastRuns]);

  // Auto-scroll
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Start evaluation
  const startEvaluation = async (maxTests?: number, categories?: string[], difficulties?: string[]) => {
    setIsEvaluating(true);
    
    try {
      const params = new URLSearchParams();
      if (maxTests) params.append('max_tests', maxTests.toString());
      if (categories?.length) params.append('categories', categories.join(','));
      if (difficulties?.length) params.append('difficulties', difficulties.join(','));
      
      const res = await fetch(`${API_URL}/api/evaluation/start?${params}`, { method: 'POST' });
      const data = await res.json();
      
      if (data.status === 'started') {
        setCurrentRun({
          run_id: data.run_id,
          model_name: data.model,
          model_key: '',
          started_at: new Date().toISOString(),
          completed_at: null,
          status: 'running',
          total_tests: data.total_tests,
          completed_tests: 0,
          passed_tests: 0,
          failed_tests: 0,
          error_tests: 0,
          accuracy: 0,
          sql_precision: 0,
          execution_rate: 0,
          avg_time_ms: 0,
          by_category: {},
          by_difficulty: {}
        });
        setEvalPolling(true);
      }
    } catch (e) {
      console.error('Start evaluation error:', e);
      setIsEvaluating(false);
    }
  };

  // Cancel evaluation
  const cancelEvaluation = async () => {
    await fetch(`${API_URL}/api/evaluation/cancel`, { method: 'POST' });
    setEvalPolling(false);
    setIsEvaluating(false);
  };

  // Download model
  const downloadModel = async (modelKey: string) => {
    await fetch(`${API_URL}/api/models/${modelKey}/download`, { method: 'POST' });
    
    // Poll for download status
    const pollDownload = setInterval(async () => {
      const res = await fetch(`${API_URL}/api/models/${modelKey}/status`);
      const data = await res.json();
      
      if (data.downloaded || data.download_progress?.status === 'completed') {
        clearInterval(pollDownload);
        loadModels();
      } else if (data.download_progress?.status === 'error') {
        clearInterval(pollDownload);
        loadModels();
      } else {
        // Update progress
        setModels(prev => prev.map(m => 
          m.model_key === modelKey 
            ? { ...m, downloading: true, download_progress: data.download_progress?.progress || 0 }
            : m
        ));
      }
    }, 3000);
  };

  // Activate model with loading state
  const activateModel = async (modelKey: string) => {
    try {
      const res = await fetch(`${API_URL}/api/models/${modelKey}/activate`, { method: 'POST' });
      const data = await res.json();
      
      if (data.status === 'loading') {
        setModelLoading({ status: 'loading', model_name: data.model_name, progress: 0, message: 'Starting...' });
        
        // Poll for loading status
        const pollLoading = setInterval(async () => {
          const statusRes = await fetch(`${API_URL}/api/models/loading`);
          const statusData = await statusRes.json();
          
          setModelLoading(statusData);
          
          if (statusData.status === 'ready' || statusData.status === 'error' || statusData.status === 'idle') {
            clearInterval(pollLoading);
            if (statusData.status === 'ready') {
              loadModels();
            }
            setTimeout(() => setModelLoading(null), 2000);
          }
        }, 1000);
      }
    } catch (e) {
      console.error('Activate model error:', e);
      setModelLoading(null);
    }
  };

  // Add custom test
  const addCustomTest = async (test: { question: string; patterns: string; category: string; difficulty: string }) => {
    try {
      const params = new URLSearchParams({
        question: test.question,
        expected_patterns: test.patterns,
        category: test.category,
        difficulty: test.difficulty,
      });
      
      const res = await fetch(`${API_URL}/api/evaluation/tests?${params}`, { method: 'POST' });
      if (res.ok) {
        loadTestCases();
      }
    } catch (e) {
      console.error('Add custom test error:', e);
    }
  };

  // Delete custom test
  const deleteTest = async (testId: string) => {
    try {
      const res = await fetch(`${API_URL}/api/evaluation/tests/${testId}`, { method: 'DELETE' });
      if (res.ok) {
        loadTestCases();
      }
    } catch (e) {
      console.error('Delete test error:', e);
    }
  };

  // Copy SQL
  const handleCopySql = (sql: string) => {
    navigator.clipboard.writeText(sql);
    setCopiedSql(sql);
    setTimeout(() => setCopiedSql(null), 2000);
  };

  // Export CSV
  const handleExport = async (query: string) => {
    try {
      const response = await fetch(`${API_URL}/api/export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, include_sql: false, natural_response: false }),
      });
      
      if (response.ok) {
        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = 'query_results.csv';
        a.click();
      }
    } catch (error) {
      console.error('Export failed:', error);
    }
  };

  // Handle form submission
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;
    await sendQuery(input.trim());
  };

  // Send query
  const sendQuery = async (query: string) => {
    const userMessage: Message = {
      id: Date.now().toString(),
      role: 'user',
      content: query,
      timestamp: new Date(),
    };

    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setIsLoading(true);

    try {
      const response = await fetch(`${API_URL}/api/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          query: query,
          include_sql: true,
          natural_response: true,
          conversation_id: activeConversationId,
        }),
      });

      const data: QueryResponse = await response.json();
      if (data.conversation_id && data.conversation_id !== activeConversationId) {
        setActiveConversationId(data.conversation_id);
        window.localStorage.setItem('activeConversationId', String(data.conversation_id));
      }

      const assistantMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: data.success 
          ? (data.natural_response || 'Query executed successfully.')
          : (data.error || 'An error occurred.'),
        sql: data.sql,
        results: data.results,
        naturalResponse: data.natural_response,
        error: data.error,
        executionTime: data.execution_time_ms,
        timestamp: new Date(),
        queryType: data.query_type,
      };

      setMessages(prev => [...prev, assistantMessage]);
      refreshHistory();
      refreshConversations();

    } catch (error) {
      const errorMessage: Message = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: 'Failed to connect to the server. Please make sure the backend is running.',
        error: error instanceof Error ? error.message : 'Unknown error',
        timestamp: new Date(),
      };
      setMessages(prev => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  // ─────────────────────────────────────────────────────────────────────────────
  // Render
  // ─────────────────────────────────────────────────────────────────────────────
  return (
    <div className="flex flex-col h-screen bg-gradient-to-b from-slate-50 to-white">
      {/* Header */}
      <header className="border-b bg-white/80 backdrop-blur-sm px-6 py-4 sticky top-0 z-10">
        <div className="max-w-5xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-blue-600 rounded-lg">
              <Database className="h-6 w-6 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900">SQL Query Assistant</h1>
              <p className="text-sm text-slate-500">Natural Language to SQL with AI</p>
            </div>
          </div>
          <div className="flex items-center gap-4">
            {overview && (
              <div className="hidden md:flex items-center gap-6 text-sm">
                <div className="flex items-center gap-2 text-slate-600">
                  <Package className="h-4 w-4" />
                  <span>{overview.unique_products} products</span>
                </div>
                <div className="flex items-center gap-2 text-slate-600">
                  <TrendingUp className="h-4 w-4" />
                  <span>{overview.total_revenue}</span>
                </div>
              </div>
            )}
            
            {/* Model Selector - Enhanced */}
            <div className="relative">
              <button
                onClick={() => setShowModelSelector(!showModelSelector)}
                disabled={modelLoading?.status === 'loading'}
                className={`flex items-center gap-2 px-3 py-2 rounded-lg transition-all border ${
                  modelLoading?.status === 'loading'
                    ? 'bg-purple-50 border-purple-300 animate-pulse'
                    : showModelSelector 
                      ? 'bg-purple-50 border-purple-200 text-purple-700' 
                      : 'bg-white border-slate-200 hover:border-purple-300 text-slate-700'
                }`}
                title="Select Model"
              >
                {modelLoading?.status === 'loading' ? (
                  <Loader2 className="h-4 w-4 animate-spin text-purple-600" />
                ) : (
                  <Cpu className="h-4 w-4" />
                )}
                <div className="flex flex-col items-start">
                  <span className="text-sm font-medium max-w-[140px] truncate">
                    {modelLoading?.status === 'loading' 
                      ? 'Loading...' 
                      : models.find(m => m.is_active)?.name || 'Qwen Coder 3B'}
                  </span>
                  {models.find(m => m.is_active) && !modelLoading && (
                    <span className={`text-[10px] leading-tight ${
                      models.find(m => m.is_active)?.category === 'accurate' 
                        ? 'text-purple-500' 
                        : models.find(m => m.is_active)?.category === 'balanced'
                          ? 'text-blue-500'
                          : 'text-green-500'
                    }`}>
                      {models.find(m => m.is_active)?.category === 'accurate' ? 'High Accuracy' : 
                       models.find(m => m.is_active)?.category === 'balanced' ? 'Balanced' : 'Fast'}
                    </span>
                  )}
                </div>
                <ChevronRight className={`h-4 w-4 transition-transform ${showModelSelector ? 'rotate-90' : ''}`} />
              </button>
              
              {showModelSelector && (
                <>
                  {/* Backdrop to close on click outside */}
                  <div className="fixed inset-0 z-40" onClick={() => setShowModelSelector(false)} />
                  <div className="absolute right-0 top-full mt-2 w-80 bg-white rounded-xl shadow-xl border border-slate-200 z-50 overflow-hidden">
                    <div className="px-4 py-3 border-b bg-gradient-to-r from-purple-50 to-indigo-50">
                      <p className="text-sm font-semibold text-slate-700">Select AI Model</p>
                      <p className="text-xs text-slate-500 mt-0.5">Choose based on speed vs accuracy needs</p>
                    </div>
                    <div className="max-h-96 overflow-y-auto">
                      {/* Group by category */}
                      {['fast', 'balanced', 'accurate'].map(category => {
                        const categoryModels = models.filter(m => m.category === category);
                        if (categoryModels.length === 0) return null;
                        return (
                          <div key={category} className="border-b last:border-b-0">
                            <div className="px-3 py-1.5 bg-slate-50 sticky top-0">
                              <span className={`text-xs font-semibold uppercase tracking-wider ${
                                category === 'fast' ? 'text-green-600' :
                                category === 'balanced' ? 'text-blue-600' : 'text-purple-600'
                              }`}>
                                {category === 'fast' ? 'Fast' : category === 'balanced' ? 'Balanced' : '⚡ High Accuracy'}
                              </span>
                            </div>
                            <div className="p-2">
                              {categoryModels.map(model => (
                                <button
                                  key={model.model_key}
                                  onClick={() => {
                                    if (model.downloaded && !model.is_active) {
                                      activateModel(model.model_key);
                                      setShowModelSelector(false);
                                    }
                                  }}
                                  disabled={!model.downloaded || model.is_active || (modelLoading?.status === 'loading')}
                                  className={`w-full text-left p-3 rounded-lg transition-all mb-1 ${
                                    model.is_active 
                                      ? 'bg-gradient-to-r from-purple-100 to-indigo-100 border-2 border-purple-400 shadow-sm' 
                                      : model.downloaded 
                                        ? 'hover:bg-slate-50 border border-transparent hover:border-slate-200 hover:shadow-sm' 
                                        : 'opacity-40 cursor-not-allowed border border-transparent bg-slate-50'
                                  }`}
                                >
                                  <div className="flex items-center justify-between">
                                    <div className="flex items-center gap-2">
                                      <span className="font-medium text-sm text-slate-800">{model.name}</span>
                                      {model.name.includes('⭐') && (
                                        <span className="px-1.5 py-0.5 bg-yellow-100 text-yellow-700 text-[10px] rounded font-semibold">BEST</span>
                                      )}
                                    </div>
                                    {model.is_active && (
                                      <span className="flex items-center gap-1 px-2 py-0.5 bg-purple-500 text-white text-xs rounded-full">
                                        <CheckCircle2 className="h-3 w-3" /> Active
                                      </span>
                                    )}
                                    {!model.downloaded && (
                                      <span className="text-xs text-slate-400 flex items-center gap-1">
                                        <HardDrive className="h-3 w-3" /> {model.size_gb}GB
                                      </span>
                                    )}
                                  </div>
                                  <p className="text-xs text-slate-500 mt-1 line-clamp-1">{model.description}</p>
                                  <div className="flex items-center gap-2 mt-1.5">
                                    <span className="text-[10px] text-slate-400 bg-slate-100 px-1.5 py-0.5 rounded">{model.size}</span>
                                    {model.downloaded && <span className="text-[10px] text-green-600">✓ Ready</span>}
                                  </div>
                                </button>
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  <div className="p-2 border-t bg-slate-50">
                    <button
                      onClick={() => {
                        setShowModelSelector(false);
                        setShowEvaluation(true);
                      }}
                      className="w-full text-center text-sm text-purple-600 hover:text-purple-800 font-medium py-1"
                    >
                      Manage & Download Models →
                    </button>
                  </div>
                </div>
                </>
              )}
            </div>
            
            {/* New Chat Button */}
            {messages.length > 0 && (
              <button
                onClick={() => {
                  setMessages([]);
                  createNewConversation();
                }}
                className="flex items-center gap-2 px-3 py-2 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 transition-colors border border-blue-200"
                title="Start New Chat"
              >
                <RefreshCw className="h-4 w-4" />
                <span className="text-sm font-medium hidden sm:inline">New Chat</span>
              </button>
            )}
            
            <button
              onClick={() => setShowHistory(!showHistory)}
              className={`p-2 rounded-lg transition-colors ${showHistory ? 'bg-blue-100 text-blue-600' : 'hover:bg-slate-100 text-slate-500'}`}
              title="Query History"
            >
              <History className="h-5 w-5" />
            </button>
            
            <button
              onClick={() => setShowEvaluation(!showEvaluation)}
              className={`p-2 rounded-lg transition-colors ${showEvaluation ? 'bg-purple-100 text-purple-600' : 'hover:bg-slate-100 text-slate-500'}`}
              title="Evaluation & Benchmark"
            >
              <FlaskConical className="h-5 w-5" />
            </button>
          </div>
        </div>
      </header>

      {/* Model Loading Overlay - Enhanced */}
      {modelLoading && modelLoading.status === 'loading' && (
        <div className="fixed inset-0 bg-gradient-to-br from-slate-900/80 to-purple-900/80 z-[60] flex items-center justify-center backdrop-blur-sm">
          <div className="bg-white rounded-2xl p-8 max-w-md w-full mx-4 shadow-2xl border border-purple-100">
            {/* Header */}
            <div className="flex items-center gap-4 mb-6">
              <div className="p-3 bg-purple-100 rounded-xl">
                <Cpu className="h-8 w-8 text-purple-600 animate-pulse" />
              </div>
              <div>
                <h3 className="font-bold text-lg text-slate-900">Loading AI Model</h3>
                <p className="text-sm text-purple-600 font-medium">{modelLoading.model_name}</p>
              </div>
            </div>
            
            {/* Progress */}
            <div className="mb-4">
              <div className="flex justify-between text-xs text-slate-500 mb-1.5">
                <span>Loading weights...</span>
                <span>{modelLoading.progress || 0}%</span>
              </div>
              <div className="h-3 bg-slate-100 rounded-full overflow-hidden">
                <div 
                  className="h-full bg-gradient-to-r from-purple-500 via-indigo-500 to-purple-600 transition-all duration-300 animate-pulse"
                  style={{ width: `${modelLoading.progress || 0}%` }}
                />
              </div>
            </div>
            
            {/* Status */}
            <div className="bg-slate-50 rounded-lg p-3 mb-4">
              <p className="text-sm text-slate-600 text-center flex items-center justify-center gap-2">
                <Loader2 className="h-4 w-4 animate-spin text-purple-500" />
                {modelLoading.message || 'Initializing neural network...'}
              </p>
            </div>
            
            {/* Tips */}
            <div className="text-center">
              <p className="text-xs text-slate-400">
                💡 Larger models provide better SQL accuracy but take longer to load
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Evaluation Panel */}
      {showEvaluation && (
        <EvaluationPanel
          models={models}
          testCases={testCases}
          currentRun={currentRun}
          pastRuns={pastRuns}
          isEvaluating={isEvaluating}
          modelLoading={modelLoading}
          onStartEvaluation={startEvaluation}
          onCancelEvaluation={cancelEvaluation}
          onAddCustomTest={addCustomTest}
          onDeleteTest={deleteTest}
          onDownloadModel={downloadModel}
          onActivateModel={activateModel}
          onClose={() => setShowEvaluation(false)}
          onRefresh={() => { loadModels(); loadPastRuns(); }}
        />
      )}

      {/* History Sidebar */}
      {showHistory && (
        <div className="fixed right-0 top-0 h-full w-80 bg-white border-l shadow-lg z-20 overflow-y-auto">
          <div className="p-4 border-b bg-slate-50">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold flex items-center gap-2">
                <History className="h-4 w-4" />
                Chats
              </h3>
              <button onClick={() => setShowHistory(false)} className="text-slate-400 hover:text-slate-600">
                <X className="h-5 w-5" />
              </button>
            </div>
          </div>
          <div className="p-4 space-y-3">
            {conversations.length === 0 ? (
              <p className="text-sm text-slate-400 text-center py-8">No chats yet</p>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.conversation_id}
                  onClick={() => loadConversation(c.conversation_id)}
                  className={`w-full text-left p-3 rounded-lg transition-colors border ${
                    activeConversationId === c.conversation_id
                      ? 'bg-blue-50 border-blue-200'
                      : 'bg-slate-50 border-transparent hover:bg-blue-50'
                  }`}
                >
                  <p className="text-sm font-medium text-slate-700 line-clamp-2">
                    {c.last_message || `Chat #${c.conversation_id}`}
                  </p>
                  <div className="flex items-center gap-3 mt-1 text-xs text-slate-400">
                    <span>{c.message_count} msgs</span>
                    {c.last_message_at && <span>{new Date(c.last_message_at).toLocaleTimeString()}</span>}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>
      )}

      {/* Messages area */}
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 space-y-6">
          {messages.length === 0 ? (
            <WelcomeSection overview={overview} suggestions={suggestions} onSuggestionClick={sendQuery} />
          ) : (
            messages.map((message) => (
              <MessageBubble 
                key={message.id} 
                message={message} 
                onCopySql={handleCopySql}
                onExport={handleExport}
                copiedSql={copiedSql}
              />
            ))
          )}
          
          {isLoading && (
            <div className="flex items-center gap-3 text-slate-500 bg-white rounded-lg p-4 shadow-sm border">
              <Loader2 className="h-5 w-5 animate-spin text-blue-600" />
              <span>Analyzing your question and querying the database...</span>
            </div>
          )}
          
          <div ref={messagesEndRef} />
        </div>
      </main>

      {/* Quick suggestions */}
      {messages.length > 0 && suggestions.length > 0 && (
        <div className="border-t bg-slate-50 px-6 py-2 overflow-x-auto">
          <div className="max-w-5xl mx-auto flex gap-2">
            <span className="text-xs text-slate-400 py-1">Try:</span>
            {suggestions[0]?.queries.slice(0, 3).map((q, i) => (
              <button
                key={i}
                onClick={() => sendQuery(q)}
                disabled={isLoading}
                className="text-xs px-3 py-1 bg-white border rounded-full hover:bg-blue-50 hover:border-blue-200 text-slate-600 disabled:opacity-50 whitespace-nowrap"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Input area */}
      <footer className="border-t bg-white p-4">
        <form onSubmit={handleSubmit} className="max-w-5xl mx-auto flex gap-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask anything about your sales data..."
            disabled={isLoading}
            className="flex-1 px-4 py-3 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent disabled:opacity-50 transition-all"
          />
          <button
            type="submit"
            disabled={isLoading || !input.trim()}
            className="px-6 py-3 bg-blue-600 text-white rounded-xl hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 font-medium transition-colors"
          >
            {isLoading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
            <span className="hidden sm:inline">Ask</span>
          </button>
        </form>
      </footer>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// EVALUATION PANEL - Full control over models and tests
// ═══════════════════════════════════════════════════════════════════════════════

interface EvaluationPanelProps {
  models: ModelInfo[];
  testCases: TestCase[];
  currentRun: EvaluationRun | null;
  pastRuns: EvaluationRun[];
  isEvaluating: boolean;
  modelLoading: { status: string; model_name?: string; progress?: number; message?: string } | null;
  onStartEvaluation: (maxTests?: number, categories?: string[], difficulties?: string[]) => void;
  onCancelEvaluation: () => void;
  onDownloadModel: (modelKey: string) => void;
  onActivateModel: (modelKey: string) => void;
  onAddCustomTest: (test: { question: string; patterns: string; category: string; difficulty: string }) => void;
  onDeleteTest: (testId: string) => void;
  onClose: () => void;
  onRefresh: () => void;
}

function EvaluationPanel({
  models, testCases, currentRun, pastRuns, isEvaluating, modelLoading,
  onStartEvaluation, onCancelEvaluation, onDownloadModel, onActivateModel, 
  onAddCustomTest, onDeleteTest, onClose, onRefresh
}: EvaluationPanelProps) {
  const [activeTab, setActiveTab] = useState<'models' | 'tests' | 'results' | 'compare'>('models');
  const [selectedCategories, setSelectedCategories] = useState<string[]>([]);
  const [selectedDifficulties, setSelectedDifficulties] = useState<string[]>([]);
  const [maxTests, setMaxTests] = useState<number>(10);
  const [showAddTest, setShowAddTest] = useState(false);
  const [newTest, setNewTest] = useState({ question: '', patterns: '', category: 'custom', difficulty: 'medium' });

  const categories = [...new Set(testCases.map(t => t.category))];
  const difficulties = [...new Set(testCases.map(t => t.difficulty))];

  const toggleCategory = (cat: string) => {
    setSelectedCategories(prev => 
      prev.includes(cat) ? prev.filter(c => c !== cat) : [...prev, cat]
    );
  };

  const toggleDifficulty = (diff: string) => {
    setSelectedDifficulties(prev => 
      prev.includes(diff) ? prev.filter(d => d !== diff) : [...prev, diff]
    );
  };

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl w-full max-w-6xl max-h-[90vh] overflow-hidden shadow-2xl">
        {/* Header */}
        <div className="bg-gradient-to-r from-purple-600 to-indigo-600 text-white px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <FlaskConical className="h-6 w-6" />
              <div>
                <h2 className="text-xl font-bold">Evaluation & Benchmark Center</h2>
                <p className="text-purple-200 text-sm">Manage models, run tests, compare results</p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button onClick={onRefresh} className="p-2 hover:bg-white/10 rounded-lg"><RefreshCw className="h-5 w-5" /></button>
              <button onClick={onClose} className="p-2 hover:bg-white/10 rounded-lg"><X className="h-5 w-5" /></button>
            </div>
          </div>
        </div>

        {/* Tabs */}
        <div className="border-b bg-slate-50">
          <div className="flex">
            {[
              { id: 'models', label: 'Models', icon: Cpu },
              { id: 'tests', label: 'Test Suite', icon: FlaskConical },
              { id: 'results', label: 'Results', icon: Activity },
              { id: 'compare', label: 'Compare', icon: Trophy },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as typeof activeTab)}
                className={`flex items-center gap-2 px-6 py-3 border-b-2 transition-colors ${
                  activeTab === tab.id 
                    ? 'border-purple-600 text-purple-600 bg-white' 
                    : 'border-transparent text-slate-500 hover:text-slate-700'
                }`}
              >
                <tab.icon className="h-4 w-4" />
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {/* Content */}
        <div className="overflow-y-auto max-h-[calc(90vh-180px)] p-6">
          {/* Models Tab */}
          {activeTab === 'models' && (
            <div className="space-y-4">
              <h3 className="font-semibold text-slate-900">Available Models</h3>
              <div className="grid md:grid-cols-2 gap-4">
                {models.map(model => (
                  <ModelCard 
                    key={model.model_key} 
                    model={model} 
                    onDownload={onDownloadModel}
                    onActivate={onActivateModel}
                  />
                ))}
              </div>
            </div>
          )}

          {/* Tests Tab */}
          {activeTab === 'tests' && (
            <div className="space-y-6">
              {/* Evaluation Controls */}
              <div className="bg-gradient-to-r from-purple-50 to-indigo-50 rounded-xl p-6">
                <h3 className="font-semibold text-slate-900 mb-4">Run Evaluation</h3>
                
                {/* Filters */}
                <div className="grid md:grid-cols-3 gap-4 mb-4">
                  <div>
                    <label className="text-sm text-slate-600 mb-2 block">Categories</label>
                    <div className="flex flex-wrap gap-2">
                      {categories.map(cat => (
                        <button
                          key={cat}
                          onClick={() => toggleCategory(cat)}
                          className={`text-xs px-3 py-1 rounded-full transition-colors ${
                            selectedCategories.includes(cat) || selectedCategories.length === 0
                              ? 'bg-purple-600 text-white'
                              : 'bg-white text-slate-600 border'
                          }`}
                        >
                          {cat}
                        </button>
                      ))}
                    </div>
                  </div>
                  
                  <div>
                    <label className="text-sm text-slate-600 mb-2 block">Difficulty</label>
                    <div className="flex flex-wrap gap-2">
                      {difficulties.map(diff => (
                        <button
                          key={diff}
                          onClick={() => toggleDifficulty(diff)}
                          className={`text-xs px-3 py-1 rounded-full transition-colors ${
                            selectedDifficulties.includes(diff) || selectedDifficulties.length === 0
                              ? 'bg-indigo-600 text-white'
                              : 'bg-white text-slate-600 border'
                          }`}
                        >
                          {diff}
                        </button>
                      ))}
                    </div>
                  </div>
                  
                  <div>
                    <label className="text-sm text-slate-600 mb-2 block">Max Tests</label>
                    <input
                      type="number"
                      min={1}
                      max={testCases.length}
                      value={maxTests}
                      onChange={(e) => setMaxTests(parseInt(e.target.value) || 10)}
                      className="w-24 px-3 py-1 border rounded-lg text-sm"
                    />
                  </div>
                </div>

                {/* Run Button */}
                <div className="flex gap-3">
                  {isEvaluating ? (
                    <button
                      onClick={onCancelEvaluation}
                      className="px-6 py-2 bg-red-600 text-white rounded-lg font-medium flex items-center gap-2"
                    >
                      <Square className="h-4 w-4" />
                      Cancel
                    </button>
                  ) : (
                    <>
                      <button
                        onClick={() => onStartEvaluation(5)}
                        className="px-6 py-2 bg-white border rounded-lg font-medium flex items-center gap-2 hover:bg-slate-50"
                      >
                        <Zap className="h-4 w-4" />
                        Quick (5)
                      </button>
                      <button
                        onClick={() => onStartEvaluation(maxTests, selectedCategories, selectedDifficulties)}
                        className="px-6 py-2 bg-purple-600 text-white rounded-lg font-medium flex items-center gap-2 hover:bg-purple-700"
                      >
                        <Play className="h-4 w-4" />
                        Run {maxTests} Tests
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* Current Run Progress */}
              {currentRun && currentRun.status === 'running' && (
                <EvaluationProgress run={currentRun} />
              )}

              {/* Add Custom Test */}
              <div className="bg-white border rounded-xl p-4">
                <div className="flex items-center justify-between mb-3">
                  <h3 className="font-semibold text-slate-900">Add Custom Test</h3>
                  <button
                    onClick={() => setShowAddTest(!showAddTest)}
                    className="text-sm text-purple-600 hover:text-purple-700"
                  >
                    {showAddTest ? 'Cancel' : '+ Add Test'}
                  </button>
                </div>
                
                {showAddTest && (
                  <div className="space-y-3">
                    <input
                      type="text"
                      placeholder="Question (e.g., What is the total revenue?)"
                      value={newTest.question}
                      onChange={(e) => setNewTest(p => ({ ...p, question: e.target.value }))}
                      className="w-full px-3 py-2 border rounded-lg text-sm"
                    />
                    <input
                      type="text"
                      placeholder="Expected SQL patterns (comma-separated: SELECT, SUM, total)"
                      value={newTest.patterns}
                      onChange={(e) => setNewTest(p => ({ ...p, patterns: e.target.value }))}
                      className="w-full px-3 py-2 border rounded-lg text-sm"
                    />
                    <div className="flex gap-3">
                      <select
                        value={newTest.category}
                        onChange={(e) => setNewTest(p => ({ ...p, category: e.target.value }))}
                        className="px-3 py-2 border rounded-lg text-sm"
                      >
                        <option value="custom">Custom</option>
                        <option value="aggregation">Aggregation</option>
                        <option value="filtering">Filtering</option>
                        <option value="top_n">Top N</option>
                        <option value="time">Time</option>
                        <option value="complex">Complex</option>
                      </select>
                      <select
                        value={newTest.difficulty}
                        onChange={(e) => setNewTest(p => ({ ...p, difficulty: e.target.value }))}
                        className="px-3 py-2 border rounded-lg text-sm"
                      >
                        <option value="easy">Easy</option>
                        <option value="medium">Medium</option>
                        <option value="hard">Hard</option>
                      </select>
                      <button
                        onClick={() => {
                          if (newTest.question && newTest.patterns) {
                            onAddCustomTest(newTest);
                            setNewTest({ question: '', patterns: '', category: 'custom', difficulty: 'medium' });
                            setShowAddTest(false);
                          }
                        }}
                        className="px-4 py-2 bg-purple-600 text-white rounded-lg text-sm font-medium hover:bg-purple-700"
                      >
                        Add
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Test Cases */}
              <div>
                <h3 className="font-semibold text-slate-900 mb-3">Test Cases ({testCases.length})</h3>
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {testCases.map(test => (
                    <TestCaseItem 
                      key={test.id} 
                      test={test}
                      onDelete={test.id.startsWith('custom_') ? () => onDeleteTest(test.id) : undefined}
                    />
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* Results Tab */}
          {activeTab === 'results' && (
            <div className="space-y-6">
              {/* Show progress while running */}
              {currentRun && currentRun.status === 'running' && (
                <EvaluationProgress run={currentRun} />
              )}
              
              {/* Show results when completed */}
              {currentRun && currentRun.status === 'completed' && (
                <EvaluationResults run={currentRun} />
              )}
              
              {/* Show message when no evaluation */}
              {!currentRun && pastRuns.length === 0 && (
                <div className="text-center py-12 text-slate-400">
                  <FlaskConical className="h-12 w-12 mx-auto mb-4 opacity-50" />
                  <p>No evaluation in progress</p>
                  <p className="text-sm mt-2">Go to "Test Suite" tab to start one</p>
                </div>
              )}
              
              <div>
                <h3 className="font-semibold text-slate-900 mb-3">Past Evaluations</h3>
                <div className="space-y-2">
                  {pastRuns.length === 0 ? (
                    <p className="text-slate-400 text-center py-8">No evaluations yet</p>
                  ) : (
                    pastRuns.map(run => (
                      <PastRunItem key={run.run_id} run={run} />
                    ))
                  )}
                </div>
              </div>
            </div>
          )}

          {/* Compare Tab */}
          {activeTab === 'compare' && (
            <ModelComparison runs={pastRuns} />
          )}
        </div>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// MODEL CARD
// ═══════════════════════════════════════════════════════════════════════════════

function ModelCard({ model, onDownload, onActivate }: { 
  model: ModelInfo; 
  onDownload: (key: string) => void;
  onActivate: (key: string) => void;
}) {
  const categoryColors: Record<string, string> = {
    fast: 'bg-green-100 text-green-700',
    balanced: 'bg-blue-100 text-blue-700',
    accurate: 'bg-purple-100 text-purple-700',
  };

  return (
    <div className={`border rounded-xl p-4 ${model.is_active ? 'ring-2 ring-purple-500 bg-purple-50' : 'bg-white'}`}>
      <div className="flex items-start justify-between mb-2">
        <div>
          <div className="flex items-center gap-2">
            <h4 className="font-semibold text-slate-900">{model.name}</h4>
            {model.is_active && (
              <span className="text-xs px-2 py-0.5 bg-purple-600 text-white rounded-full">Active</span>
            )}
          </div>
          <p className="text-sm text-slate-500">{model.size} parameters</p>
        </div>
        <span className={`text-xs px-2 py-0.5 rounded-full ${categoryColors[model.category] || 'bg-slate-100 text-slate-600'}`}>
          {model.category}
        </span>
      </div>
      
      <p className="text-sm text-slate-600 mb-3">{model.description}</p>
      
      <div className="flex items-center gap-2 text-xs text-slate-500 mb-3">
        <HardDrive className="h-3 w-3" />
        <span>{model.size_gb} GB</span>
        <span className="text-slate-300">•</span>
        <span>{model.recommended_for}</span>
      </div>

      {/* Download Progress */}
      {model.downloading && (
        <div className="mb-3">
          <div className="flex items-center justify-between text-xs mb-1">
            <span className="text-slate-600">Downloading...</span>
            <span className="text-slate-600">{Math.round(model.download_progress)}%</span>
          </div>
          <div className="h-2 bg-slate-200 rounded-full overflow-hidden">
            <div 
              className="h-full bg-purple-600 transition-all" 
              style={{ width: `${model.download_progress}%` }}
            />
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="flex gap-2">
        {!model.downloaded && !model.downloading && (
          <button
            onClick={() => onDownload(model.model_key)}
            className="flex-1 px-3 py-2 bg-slate-100 text-slate-700 rounded-lg text-sm font-medium hover:bg-slate-200 flex items-center justify-center gap-2"
          >
            <Download className="h-4 w-4" />
            Download
          </button>
        )}
        {model.downloaded && !model.is_active && (
          <button
            onClick={() => onActivate(model.model_key)}
            className="flex-1 px-3 py-2 bg-purple-600 text-white rounded-lg text-sm font-medium hover:bg-purple-700 flex items-center justify-center gap-2"
          >
            <Play className="h-4 w-4" />
            Activate
          </button>
        )}
        {model.is_active && (
          <div className="flex-1 px-3 py-2 bg-green-100 text-green-700 rounded-lg text-sm font-medium flex items-center justify-center gap-2">
            <CheckCircle2 className="h-4 w-4" />
            Active
          </div>
        )}
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// TEST CASE ITEM
// ═══════════════════════════════════════════════════════════════════════════════

function TestCaseItem({ test, onDelete }: { test: TestCase; onDelete?: () => void }) {
  const difficultyColors: Record<string, string> = {
    easy: 'bg-green-100 text-green-700',
    medium: 'bg-yellow-100 text-yellow-700',
    hard: 'bg-red-100 text-red-700',
  };

  return (
    <div className="border rounded-lg p-3 bg-white">
      <div className="flex items-start justify-between">
        <div className="flex-1">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs font-mono text-slate-400">{test.id}</span>
            <span className={`text-xs px-2 py-0.5 rounded ${difficultyColors[test.difficulty] || 'bg-slate-100'}`}>
              {test.difficulty}
            </span>
            <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600">
              {test.category}
            </span>
            {test.id.startsWith('custom_') && (
              <span className="text-xs px-2 py-0.5 rounded bg-purple-100 text-purple-700">
                Custom
              </span>
            )}
          </div>
          <p className="text-sm text-slate-700">{test.question}</p>
        </div>
        {onDelete && (
          <button
            onClick={onDelete}
            className="text-red-400 hover:text-red-600 p-1"
            title="Delete custom test"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// EVALUATION PROGRESS
// ═══════════════════════════════════════════════════════════════════════════════

function EvaluationProgress({ run }: { run: EvaluationRun }) {
  const progress = run.total_tests > 0 ? (run.completed_tests / run.total_tests) * 100 : 0;

  return (
    <div className="bg-white border rounded-xl p-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h4 className="font-semibold text-slate-900">Evaluation in Progress</h4>
          <p className="text-sm text-slate-500">{run.model_name}</p>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <span className="text-green-600">{run.passed_tests} passed</span>
          <span className="text-red-600">{run.failed_tests} failed</span>
          <span className="text-slate-600">{run.completed_tests}/{run.total_tests}</span>
        </div>
      </div>
      
      <div className="h-3 bg-slate-200 rounded-full overflow-hidden mb-4">
        <div 
          className="h-full bg-gradient-to-r from-purple-500 to-indigo-500 transition-all"
          style={{ width: `${progress}%` }}
        />
      </div>

      {/* Recent Results */}
      {run.test_results && run.test_results.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs text-slate-500">Recent:</p>
          {run.test_results.slice(-3).map((result, i) => (
            <div key={i} className="flex items-center gap-2 text-sm">
              {result.status === 'passed' ? (
                <CheckCircle2 className="h-4 w-4 text-green-500" />
              ) : result.status === 'failed' ? (
                <XCircle className="h-4 w-4 text-red-500" />
              ) : (
                <AlertCircle className="h-4 w-4 text-yellow-500" />
              )}
              <span className="text-slate-600">{result.question}</span>
              <span className="text-slate-400 text-xs">{result.execution_time_ms}ms</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// EVALUATION RESULTS
// ═══════════════════════════════════════════════════════════════════════════════

function EvaluationResults({ run }: { run: EvaluationRun }) {
  return (
    <div className="bg-gradient-to-r from-green-50 to-emerald-50 border border-green-200 rounded-xl p-6">
      <div className="flex items-center gap-3 mb-4">
        <CheckCircle2 className="h-8 w-8 text-green-500" />
        <div>
          <h4 className="font-semibold text-slate-900">Evaluation Complete</h4>
          <p className="text-sm text-slate-500">{run.model_name}</p>
        </div>
      </div>
      
      {/* Metrics */}
      <div className="grid grid-cols-4 gap-4 mb-6">
        <MetricBox label="Accuracy" value={`${(run.accuracy * 100).toFixed(1)}%`} color="green" />
        <MetricBox label="SQL Precision" value={`${(run.sql_precision * 100).toFixed(1)}%`} color="blue" />
        <MetricBox label="Execution Rate" value={`${(run.execution_rate * 100).toFixed(1)}%`} color="purple" />
        <MetricBox label="Avg Time" value={`${run.avg_time_ms.toFixed(0)}ms`} color="orange" />
      </div>

      {/* By Category */}
      {Object.keys(run.by_category).length > 0 && (
        <div className="mb-4">
          <h5 className="text-sm font-medium text-slate-700 mb-2">By Category</h5>
          <div className="flex flex-wrap gap-2">
            {Object.entries(run.by_category).map(([cat, data]) => (
              <div key={cat} className="bg-white rounded-lg px-3 py-2 text-sm">
                <span className="text-slate-600">{cat}:</span>
                <span className="ml-1 font-medium">{data.passed}/{data.total}</span>
                <span className="ml-1 text-slate-400">({(data.accuracy * 100).toFixed(0)}%)</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Test Results */}
      {run.test_results && run.test_results.length > 0 && (
        <div>
          <h5 className="text-sm font-medium text-slate-700 mb-2">Test Results</h5>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {run.test_results.map((result, i) => (
              <TestResultItem key={i} result={result} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function TestResultItem({ result }: { result: TestResult }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className={`border rounded-lg ${result.status === 'passed' ? 'bg-green-50 border-green-200' : result.status === 'failed' ? 'bg-red-50 border-red-200' : 'bg-yellow-50 border-yellow-200'}`}>
      <button 
        onClick={() => setExpanded(!expanded)}
        className="w-full p-3 flex items-center gap-2 text-left"
      >
        {result.status === 'passed' ? (
          <CheckCircle2 className="h-4 w-4 text-green-500" />
        ) : result.status === 'failed' ? (
          <XCircle className="h-4 w-4 text-red-500" />
        ) : (
          <AlertCircle className="h-4 w-4 text-yellow-500" />
        )}
        <span className="flex-1 text-sm text-slate-700">{result.question}</span>
        <span className="text-xs text-slate-400">{result.execution_time_ms}ms</span>
        <ChevronRight className={`h-4 w-4 text-slate-400 transition-transform ${expanded ? 'rotate-90' : ''}`} />
      </button>
      
      {expanded && (
        <div className="px-3 pb-3 pt-0 text-sm space-y-2">
          {result.generated_sql && (
            <div>
              <p className="text-xs text-slate-500 mb-1">Generated SQL:</p>
              <code className="block bg-white rounded p-2 text-xs overflow-x-auto">{result.generated_sql}</code>
            </div>
          )}
          {result.execution_error && (
            <div className="text-red-600 text-xs">{result.execution_error}</div>
          )}
          <div className="flex gap-4 text-xs text-slate-500">
            <span>Patterns: {result.patterns_matched.length}/{result.expected_patterns.length}</span>
            <span>Rows: {result.row_count}{result.expected_row_count !== null ? ` (expected ${result.expected_row_count})` : ''}</span>
          </div>
        </div>
      )}
    </div>
  );
}

function MetricBox({ label, value, color }: { label: string; value: string; color: string }) {
  const colors: Record<string, string> = {
    green: 'bg-green-100 text-green-800',
    blue: 'bg-blue-100 text-blue-800',
    purple: 'bg-purple-100 text-purple-800',
    orange: 'bg-orange-100 text-orange-800',
  };

  return (
    <div className={`${colors[color]} rounded-lg p-3 text-center`}>
      <p className="text-2xl font-bold">{value}</p>
      <p className="text-xs">{label}</p>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// PAST RUN ITEM
// ═══════════════════════════════════════════════════════════════════════════════

function PastRunItem({ run }: { run: EvaluationRun }) {
  return (
    <div className="border rounded-lg p-4 bg-white">
      <div className="flex items-center justify-between">
        <div>
          <p className="font-medium text-slate-900">{run.model_name}</p>
          <p className="text-xs text-slate-400">{new Date(run.started_at).toLocaleString()}</p>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <span className={`px-2 py-0.5 rounded ${run.accuracy >= 0.8 ? 'bg-green-100 text-green-700' : run.accuracy >= 0.5 ? 'bg-yellow-100 text-yellow-700' : 'bg-red-100 text-red-700'}`}>
            {(run.accuracy * 100).toFixed(0)}% accuracy
          </span>
          <span className="text-slate-500">{run.passed_tests}/{run.total_tests} passed</span>
          <span className="text-slate-400">{run.avg_time_ms.toFixed(0)}ms avg</span>
        </div>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// MODEL COMPARISON
// ═══════════════════════════════════════════════════════════════════════════════

function ModelComparison({ runs }: { runs: EvaluationRun[] }) {
  // Get best result per model
  const bestByModel: Record<string, EvaluationRun> = {};
  for (const run of runs) {
    if (run.status !== 'completed') continue;
    const key = run.model_key || run.model_name;
    if (!bestByModel[key] || run.accuracy > bestByModel[key].accuracy) {
      bestByModel[key] = run;
    }
  }

  const sortedModels = Object.values(bestByModel).sort((a, b) => b.accuracy - a.accuracy);

  if (sortedModels.length === 0) {
    return (
      <div className="text-center py-12">
        <Trophy className="h-16 w-16 text-slate-300 mx-auto mb-4" />
        <h3 className="text-lg font-medium text-slate-600 mb-2">No benchmarks yet</h3>
        <p className="text-slate-400">Run evaluations to compare models</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Best Model Banner */}
      {sortedModels[0] && (
        <div className="bg-gradient-to-r from-amber-50 to-yellow-50 border-2 border-amber-200 rounded-xl p-6">
          <div className="flex items-center gap-3 mb-4">
            <Trophy className="h-8 w-8 text-amber-500" />
            <div>
              <p className="text-sm text-amber-600 font-medium">Best Performing Model</p>
              <h3 className="text-xl font-bold text-slate-900">{sortedModels[0].model_name}</h3>
            </div>
          </div>
          <div className="grid grid-cols-4 gap-4">
            <MetricBox label="Accuracy" value={`${(sortedModels[0].accuracy * 100).toFixed(0)}%`} color="orange" />
            <MetricBox label="SQL Precision" value={`${(sortedModels[0].sql_precision * 100).toFixed(0)}%`} color="orange" />
            <MetricBox label="Exec Rate" value={`${(sortedModels[0].execution_rate * 100).toFixed(0)}%`} color="orange" />
            <MetricBox label="Avg Time" value={`${sortedModels[0].avg_time_ms.toFixed(0)}ms`} color="orange" />
          </div>
        </div>
      )}

      {/* Comparison Table */}
      <div>
        <h3 className="font-semibold text-slate-900 mb-3">Model Rankings</h3>
        <table className="w-full">
          <thead>
            <tr className="border-b">
              <th className="text-left py-3 px-4 text-sm font-medium text-slate-500">Rank</th>
              <th className="text-left py-3 px-4 text-sm font-medium text-slate-500">Model</th>
              <th className="text-right py-3 px-4 text-sm font-medium text-slate-500">Accuracy</th>
              <th className="text-right py-3 px-4 text-sm font-medium text-slate-500">SQL Precision</th>
              <th className="text-right py-3 px-4 text-sm font-medium text-slate-500">Avg Time</th>
              <th className="text-right py-3 px-4 text-sm font-medium text-slate-500">Tests</th>
            </tr>
          </thead>
          <tbody>
            {sortedModels.map((model, i) => (
              <tr key={model.run_id} className={`border-b ${i === 0 ? 'bg-amber-50' : ''}`}>
                <td className="py-3 px-4">
                  {i === 0 ? <Trophy className="h-5 w-5 text-amber-500" /> : <span className="text-slate-400">#{i + 1}</span>}
                </td>
                <td className="py-3 px-4 font-medium text-slate-900">{model.model_name}</td>
                <td className="py-3 px-4 text-right">
                  <AccuracyBar value={model.accuracy} />
                </td>
                <td className="py-3 px-4 text-right text-sm text-slate-700">{(model.sql_precision * 100).toFixed(0)}%</td>
                <td className="py-3 px-4 text-right text-sm text-slate-700">{model.avg_time_ms.toFixed(0)}ms</td>
                <td className="py-3 px-4 text-right text-sm text-slate-700">{model.passed_tests}/{model.total_tests}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function AccuracyBar({ value }: { value: number }) {
  const percentage = value * 100;
  const color = percentage >= 80 ? 'bg-green-500' : percentage >= 50 ? 'bg-amber-500' : 'bg-red-500';

  return (
    <div className="flex items-center gap-2 justify-end">
      <div className="w-24 h-2 bg-slate-200 rounded-full overflow-hidden">
        <div className={`h-full ${color}`} style={{ width: `${percentage}%` }} />
      </div>
      <span className="text-sm font-medium text-slate-700 w-12 text-right">{percentage.toFixed(0)}%</span>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// WELCOME SECTION
// ═══════════════════════════════════════════════════════════════════════════════

interface WelcomeSectionProps {
  overview: DataOverview | null;
  suggestions: SuggestionCategory[];
  onSuggestionClick: (query: string) => void;
}

function WelcomeSection({ overview, suggestions, onSuggestionClick }: WelcomeSectionProps) {
  return (
    <div className="space-y-8">
      <div className="text-center py-8">
        <div className="inline-flex items-center justify-center w-16 h-16 bg-blue-100 rounded-2xl mb-4">
          <Sparkles className="h-8 w-8 text-blue-600" />
        </div>
        <h2 className="text-2xl font-bold text-slate-900 mb-2">What would you like to know?</h2>
        <p className="text-slate-500 max-w-md mx-auto">
          Ask questions in plain English and I&apos;ll translate them to SQL.
        </p>
      </div>

      {overview && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <StatCard icon={<Package className="h-5 w-5" />} label="Products" value={overview.unique_products.toString()} color="blue" />
          <StatCard icon={<Users className="h-5 w-5" />} label="Waiters" value={overview.unique_waiters.toString()} color="green" />
          <StatCard icon={<TrendingUp className="h-5 w-5" />} label="Revenue" value={overview.total_revenue} color="purple" />
          <StatCard icon={<Clock className="h-5 w-5" />} label="Busiest Day" value={overview.busiest_day?.day || 'N/A'} color="orange" />
        </div>
      )}

      {overview?.top_product && (
        <div className="bg-gradient-to-r from-blue-500 to-blue-600 rounded-xl p-6 text-white">
          <p className="text-blue-100 text-sm mb-1">Top Selling Product</p>
          <p className="text-2xl font-bold">{overview.top_product.name}</p>
          <p className="text-blue-100">{overview.top_product.quantity.toLocaleString()} units sold</p>
        </div>
      )}

      <div className="space-y-4">
        <h3 className="text-sm font-medium text-slate-400 uppercase tracking-wider">Suggested Questions</h3>
        <div className="grid md:grid-cols-2 gap-4">
          {suggestions.map((category) => (
            <div key={category.category} className="bg-white rounded-xl border p-4 space-y-3">
              <h4 className="font-medium text-slate-700">{category.category}</h4>
              <div className="space-y-2">
                {category.queries.map((query, i) => (
                  <button
                    key={i}
                    onClick={() => onSuggestionClick(query)}
                    className="w-full text-left px-3 py-2 text-sm text-slate-600 bg-slate-50 rounded-lg hover:bg-blue-50 hover:text-blue-700 transition-colors"
                  >
                    {query}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// STAT CARD
// ═══════════════════════════════════════════════════════════════════════════════

function StatCard({ icon, label, value, color }: { icon: React.ReactNode; label: string; value: string; color: 'blue' | 'green' | 'purple' | 'orange' }) {
  const colors = {
    blue: 'bg-blue-50 text-blue-600',
    green: 'bg-green-50 text-green-600',
    purple: 'bg-purple-50 text-purple-600',
    orange: 'bg-orange-50 text-orange-600',
  };

  return (
    <div className="bg-white rounded-xl border p-4">
      <div className={`inline-flex p-2 rounded-lg ${colors[color]} mb-2`}>{icon}</div>
      <p className="text-2xl font-bold text-slate-900">{value}</p>
      <p className="text-sm text-slate-500">{label}</p>
    </div>
  );
}

// ═══════════════════════════════════════════════════════════════════════════════
// MESSAGE BUBBLE
// ═══════════════════════════════════════════════════════════════════════════════

interface MessageBubbleProps {
  message: Message;
  onCopySql: (sql: string) => void;
  onExport: (query: string) => void;
  copiedSql: string | null;
}

function MessageBubble({ message, onCopySql, onExport, copiedSql }: MessageBubbleProps) {
  const isUser = message.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[80%] bg-blue-600 text-white rounded-2xl rounded-br-md px-4 py-3">
          <p>{message.content}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="max-w-[90%] bg-white rounded-2xl rounded-bl-md shadow-sm border overflow-hidden">
        <div className="px-5 py-4">
          {message.queryType && message.queryType !== 'database' && (
            <span className={`text-xs px-2 py-0.5 rounded-full mb-2 inline-block ${
              message.queryType === 'conversation' ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'
            }`}>
              {message.queryType === 'conversation' ? 'Chat' : 'Off-topic'}
            </span>
          )}
          
          <div 
            className="prose prose-slate prose-sm max-w-none"
            dangerouslySetInnerHTML={{ 
              __html: message.content
                .replace(/\*\*(.*?)\*\*/g, '<strong class="text-blue-600">$1</strong>')
                .replace(/\n/g, '<br/>')
            }}
          />
          
          {message.executionTime && message.queryType === 'database' && (
            <p className="text-xs text-slate-400 mt-2">Completed in {(message.executionTime / 1000).toFixed(1)}s</p>
          )}
        </div>

        {message.sql && (
          <div className="border-t bg-slate-50 px-5 py-3">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-slate-500">Generated SQL</span>
              <button onClick={() => onCopySql(message.sql!)} className="flex items-center gap-1 text-xs text-slate-500 hover:text-blue-600">
                {copiedSql === message.sql ? <><Check className="h-3 w-3" /> Copied!</> : <><Copy className="h-3 w-3" /> Copy</>}
              </button>
            </div>
            <pre className="text-xs text-slate-700 bg-white rounded-lg p-3 overflow-x-auto border"><code>{message.sql}</code></pre>
          </div>
        )}

        {message.results && message.results.length > 0 && (
          <div className="border-t px-5 py-3">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-medium text-slate-500">Results ({message.results.length} rows)</span>
              <button onClick={() => onExport(message.content)} className="flex items-center gap-1 text-xs text-slate-500 hover:text-blue-600">
                <Download className="h-3 w-3" /> Export CSV
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200">
                    {Object.keys(message.results[0]).map((key) => (
                      <th key={key} className="text-left py-2 px-3 text-xs font-medium text-slate-500 bg-slate-50">{key}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {message.results.slice(0, 10).map((row, i) => (
                    <tr key={i} className="border-b border-slate-100 last:border-0">
                      {Object.values(row).map((val, j) => (
                        <td key={j} className="py-2 px-3 text-slate-700">
                          {typeof val === 'number' ? val.toLocaleString() : String(val)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              {message.results.length > 10 && (
                <p className="text-xs text-slate-400 mt-2 text-center">Showing 10 of {message.results.length} results</p>
              )}
            </div>
          </div>
        )}

        {message.error && !message.results && (
          <div className="border-t bg-red-50 px-5 py-3">
            <p className="text-sm text-red-600">{message.error}</p>
          </div>
        )}
      </div>
    </div>
  );
}
