"use client";

import React, { useEffect, useState, useCallback } from "react";
import {
  Sparkles,
  Film,
  Download,
  Copy,
  Check,
  RefreshCw,
  Trash2,
  MapPin,
  Layers,
  Mic,
  Save,
  LogOut,
  Clock,
  AlertCircle,
} from "lucide-react";
import { API_BASE_URL } from "@/lib/api";

interface SceneItem {
  label: string;
  value: string;
  sub?: string;
  weight?: number;
}

interface HsvmScene {
  id: number;
  template: string;
  kicker: string;
  headline1: string;
  headline2: string;
  hero_stat: string;
  callout: string;
  source: string;
  prop: string;
  prop2?: string;
  items: SceneItem[];
  narration: string;
}

interface HsvmCover {
  line1: string;
  line2: string;
  red_bar: string;
  bottom_ticker: string;
  props: string[];
}

interface HsvmEpisode {
  id: string;
  title: string;
  brand_name: string;
  episode_code: string;
  location_preset: string;
  broll_query: string;
  topic?: string;
  tiktok_caption: string;
  pinned_comment: string;
  status: "DRAFT" | "RENDERING" | "COMPLETED" | "FAILED";
  progress: number;
  step_message: string;
  video_url?: string | null;
  thumb_url?: string | null;
  error?: string | null;
  cover: HsvmCover;
  scenes: HsvmScene[];
  updated_at?: number;
}

interface EpisodeSummary {
  id: string;
  title: string;
  episode_code: string;
  brand_name: string;
  status: string;
  progress: number;
  video_url?: string | null;
  thumb_url?: string | null;
  updated_at: number;
}

interface StudioMeta {
  locations: Array<{ id: string; label: string }>;
  props: Array<{ id: string; label: string }>;
  templates: Array<{ id: string; label: string }>;
  starters: Array<{ title: string; location: string; broll_query: string; topic: string }>;
}

export default function HoSoViMoStudioPage() {
  const [meta, setMeta] = useState<StudioMeta | null>(null);
  const [healthOk, setHealthOk] = useState<boolean | null>(null);
  const [episodes, setEpisodes] = useState<EpisodeSummary[]>([]);

  // Form inputs
  const [brandName, setBrandName] = useState("HỒ SƠ VĨ MÔ");
  const [episodeCode, setEpisodeCode] = useState("TẬP 04");
  const [locationPreset, setLocationPreset] = useState("shanghai_lujiazui");
  const [brollQuery, setBrollQuery] = useState("");
  const [topic, setTopic] = useState("");
  const [fps, setFps] = useState<number>(30);

  // Active episode state
  const [activeEp, setActiveEp] = useState<HsvmEpisode | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isUpdatingThumb, setIsUpdatingThumb] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const loadEpisodes = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes`, { cache: "no-store" });
      if (res.ok) {
        const data = await res.json();
        setEpisodes(data.episodes || []);
      }
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const [mRes, hRes] = await Promise.all([
          fetch(`${API_BASE_URL}/api/v1/hosovimo/meta`, { cache: "no-store" }),
          fetch(`${API_BASE_URL}/health`, { cache: "no-store" }),
        ]);
        if (mRes.ok) {
          const m = await mRes.json();
          setMeta(m);
          if (m.starters?.[0]) {
            setTopic(m.starters[0].topic);
            setLocationPreset(m.starters[0].location);
            setBrollQuery(m.starters[0].broll_query);
          }
        }
        setHealthOk(hRes.ok);
      } catch {
        setHealthOk(false);
      }
      loadEpisodes();
    })();
  }, [loadEpisodes]);

  // Poll active episode while RENDERING
  useEffect(() => {
    if (!activeEp || activeEp.status !== "RENDERING") return;
    const timer = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes/${activeEp.id}`, { cache: "no-store" });
        if (res.ok) {
          const updated: HsvmEpisode = await res.json();
          setActiveEp(updated);
          if (updated.status !== "RENDERING") {
            loadEpisodes();
          }
        }
      } catch {
        /* retry next tick */
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [activeEp, loadEpisodes]);

  const handleGenerateScript = async (e: React.FormEvent) => {
    e.preventDefault();
    if (topic.trim().length < 10) {
      setErrorMsg("Nhập chủ đề và số liệu chi tiết hơn (tối thiểu 10 ký tự).");
      return;
    }
    setErrorMsg(null);
    setIsGenerating(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/generate-script`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          brand_name: brandName,
          episode_code: episodeCode,
          location_preset: locationPreset,
          broll_query: brollQuery || undefined,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Không tạo được kịch bản");
      setActiveEp(data);
      loadEpisodes();
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi gọi AI viết kịch bản.");
    } finally {
      setIsGenerating(false);
    }
  };

  const openEpisode = async (id: string) => {
    setErrorMsg(null);
    const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes/${id}`, { cache: "no-store" });
    if (res.ok) {
      setActiveEp(await res.json());
    }
  };

  const saveActiveEpisode = async (epToSave?: HsvmEpisode) => {
    const ep = epToSave || activeEp;
    if (!ep) return null;
    setIsSaving(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes/${ep.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(ep),
      });
      if (!res.ok) throw new Error("Lưu thất bại");
      const saved: HsvmEpisode = await res.json();
      setActiveEp(saved);
      loadEpisodes();
      return saved;
    } catch (err: any) {
      setErrorMsg(err?.message || "Lưu thất bại");
      return null;
    } finally {
      setIsSaving(false);
    }
  };

  const handleRefreshThumb = async () => {
    if (!activeEp) return;
    setIsUpdatingThumb(true);
    try {
      await saveActiveEpisode(activeEp);
      const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes/${activeEp.id}/preview-thumb`, {
        method: "POST",
      });
      if (res.ok) {
        setActiveEp(await res.json());
      }
    } finally {
      setIsUpdatingThumb(false);
    }
  };

  const handleStartRender = async () => {
    if (!activeEp) return;
    setErrorMsg(null);
    const saved = await saveActiveEpisode(activeEp);
    if (!saved) return;
    const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes/${saved.id}/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fps }),
    });
    if (res.ok) {
      setActiveEp(await res.json());
      loadEpisodes();
    } else {
      const d = await res.json().catch(() => ({}));
      setErrorMsg(d.detail || "Không thể khởi chạy xuất video.");
    }
  };

  const handleDeleteEpisode = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes/${id}`, { method: "DELETE" });
    if (activeEp?.id === id) setActiveEp(null);
    loadEpisodes();
  };

  const updateScene = (idx: number, patch: Partial<HsvmScene>) => {
    if (!activeEp) return;
    const scenes = activeEp.scenes.map((sc, i) => (i === idx ? { ...sc, ...patch } : sc));
    setActiveEp({ ...activeEp, scenes });
  };

  const updateSceneItem = (scIdx: number, itemIdx: number, patch: Partial<SceneItem>) => {
    if (!activeEp) return;
    const scenes = activeEp.scenes.map((sc, i) => {
      if (i !== scIdx) return sc;
      const items = [...(sc.items || [])];
      while (items.length <= itemIdx) items.push({ label: "", value: "", sub: "", weight: 0.6 });
      items[itemIdx] = { ...items[itemIdx], ...patch };
      return { ...sc, items };
    });
    setActiveEp({ ...activeEp, scenes });
  };

  const copyText = (key: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 1800);
  };

  const totalWords = activeEp
    ? activeEp.scenes.reduce((acc, s) => acc + (s.narration || "").trim().split(/\s+/).filter(Boolean).length, 0)
    : 0;

  return (
    <div className="min-h-screen bg-[#0B1018] text-slate-100">
      {/* Top Broadcast Header */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0B1018]/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-amber-500/15 ring-1 ring-amber-400/50">
              <Film className="h-5 w-5 text-amber-400" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-black tracking-wide text-amber-400 sm:text-lg">
                  HỒ SƠ VĨ MÔ STUDIO
                </h1>
                <span className="rounded-md bg-cyan-500/15 px-2 py-0.5 text-[11px] font-bold text-cyan-300 ring-1 ring-cyan-400/30">
                  V2.5 ENGINE
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Vệ tinh Esri thật · B-roll Pixabay · Đồ họa Navy-Amber · Giọng Hà Nội cố định
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span
              className={`hidden items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold sm:inline-flex ${
                healthOk
                  ? "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30"
                  : "bg-slate-800 text-slate-400"
              }`}
            >
              <span className={`h-2 w-2 rounded-full ${healthOk ? "bg-emerald-400" : "bg-slate-500"}`} />
              {healthOk ? "Server sẵn sàng" : "Đang kết nối..."}
            </span>
            <a
              href="/_auth/logout"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:border-slate-500 hover:text-white"
            >
              <LogOut className="h-3.5 w-3.5" />
              Thoát
            </a>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-7xl grid-cols-1 gap-6 px-4 py-6 sm:px-6 lg:grid-cols-12">
        {/* LEFT COLUMN: Script Generator + Saved Episodes */}
        <section className="space-y-6 lg:col-span-4">
          <form
            onSubmit={handleGenerateScript}
            className="rounded-2xl border border-slate-800 bg-[#111827]/90 p-5 shadow-xl"
          >
            <div className="mb-4 flex items-center justify-between">
              <h2 className="flex items-center gap-2 text-sm font-extrabold uppercase tracking-wider text-amber-400">
                <Sparkles className="h-4 w-4" />
                1. Nhập Chủ Đề & Số Liệu
              </h2>
            </div>

            {/* Quick Starter Presets */}
            {meta?.starters && (
              <div className="mb-4">
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                  Mẫu chủ đề nóng (bấm điền nhanh):
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {meta.starters.map((st, i) => (
                    <button
                      type="button"
                      key={i}
                      onClick={() => {
                        setTopic(st.topic);
                        setLocationPreset(st.location);
                        setBrollQuery(st.broll_query);
                      }}
                      className="rounded-lg border border-slate-700/80 bg-slate-900/90 px-2.5 py-1 text-left text-[11px] font-medium text-cyan-300 transition hover:border-amber-400/60 hover:text-amber-300"
                    >
                      {st.title.slice(0, 34)}...
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-300">Tên kênh</label>
                <input
                  value={brandName}
                  onChange={(e) => setBrandName(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-amber-400 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-300">Mã tập</label>
                <input
                  value={episodeCode}
                  onChange={(e) => setEpisodeCode(e.target.value)}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-amber-400 focus:outline-none"
                />
              </div>
            </div>

            <div className="mt-3">
              <label className="mb-1 flex items-center gap-1 text-xs font-semibold text-slate-300">
                <MapPin className="h-3.5 w-3.5 text-cyan-400" />
                Tọa độ vệ tinh thật (2,4 giây mở đầu)
              </label>
              <select
                value={locationPreset}
                onChange={(e) => setLocationPreset(e.target.value)}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-amber-400 focus:outline-none"
              >
                {(meta?.locations || []).map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="mt-3">
              <label className="mb-1 block text-xs font-semibold text-slate-300">
                Từ khóa B-roll Pixabay (tiếng Anh, tùy chọn)
              </label>
              <input
                value={brollQuery}
                onChange={(e) => setBrollQuery(e.target.value)}
                placeholder="VD: hanoi skyline traffic, microchip circuit, cargo ship"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white placeholder:text-slate-600 focus:border-amber-400 focus:outline-none"
              />
            </div>

            <div className="mt-3">
              <label className="mb-1 block text-xs font-semibold text-slate-300">
                Chủ đề & Các con số thật muốn phân tích
              </label>
              <textarea
                rows={6}
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="Nhập chủ đề + 3-5 con số thật + góc nhìn sắc bén..."
                className="w-full rounded-xl border border-slate-700 bg-slate-950 p-3 text-sm leading-relaxed text-white placeholder:text-slate-600 focus:border-amber-400 focus:outline-none"
              />
            </div>

            {errorMsg && (
              <div className="mt-3 flex items-start gap-2 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{errorMsg}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={isGenerating}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-amber-500 to-yellow-400 px-4 py-3 text-sm font-extrabold text-slate-950 shadow-lg shadow-amber-500/20 transition hover:brightness-110 disabled:opacity-50"
            >
              {isGenerating ? (
                <>
                  <RefreshCw className="h-4 w-4 animate-spin" />
                  Đang viết kịch bản 9 cảnh...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Tạo Kịch Bản 9 Cảnh Bằng AI
                </>
              )}
            </button>
          </form>

          {/* Saved Episodes History */}
          <div className="rounded-2xl border border-slate-800 bg-[#111827]/90 p-5">
            <h3 className="mb-3 flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-cyan-400">
              <Clock className="h-4 w-4" />
              Các tập đã lưu ({episodes.length})
            </h3>
            {episodes.length === 0 ? (
              <p className="text-xs text-slate-500">Chưa có tập nào. Bấm tạo kịch bản ở trên để bắt đầu.</p>
            ) : (
              <div className="space-y-2">
                {episodes.map((ep) => (
                  <div
                    key={ep.id}
                    onClick={() => openEpisode(ep.id)}
                    className={`group flex cursor-pointer items-center justify-between rounded-xl border p-3 transition ${
                      activeEp?.id === ep.id
                        ? "border-amber-400/70 bg-amber-500/10"
                        : "border-slate-800 bg-slate-950/70 hover:border-slate-600"
                    }`}
                  >
                    <div className="min-w-0 pr-2">
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-bold text-amber-400">{ep.episode_code}</span>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                            ep.status === "COMPLETED"
                              ? "bg-emerald-500/20 text-emerald-300"
                              : ep.status === "RENDERING"
                              ? "bg-cyan-500/20 text-cyan-300"
                              : ep.status === "FAILED"
                              ? "bg-red-500/20 text-red-300"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {ep.status === "RENDERING" ? `${ep.progress}%` : ep.status}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-xs font-semibold text-slate-200">{ep.title}</p>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => handleDeleteEpisode(ep.id, e)}
                      className="rounded-lg p-1.5 text-slate-500 opacity-60 hover:bg-red-500/15 hover:text-red-400 group-hover:opacity-100"
                      title="Xóa tập này"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        {/* RIGHT COLUMN: Cover Studio + Render Output + 9-Scene Editor */}
        <section className="space-y-6 lg:col-span-8">
          {!activeEp ? (
            <div className="flex min-h-[520px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-[#111827]/40 p-10 text-center">
              <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-amber-500/10 ring-1 ring-amber-400/30">
                <Layers className="h-7 w-7 text-amber-400" />
              </div>
              <h2 className="text-lg font-extrabold text-white">Studio chuyên biệt cho HỒ SƠ VĨ MÔ</h2>
              <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-400">
                Chọn 1 mẫu chủ đề bên trái hoặc gõ số liệu mới của bạn rồi bấm{" "}
                <strong className="text-amber-400">Tạo Kịch Bản 9 Cảnh</strong>. Bạn sẽ duyệt được cả ảnh bìa 3:4 lẫn
                từng cảnh trước khi bấm xuất MP4.
              </p>
            </div>
          ) : (
            <>
              {/* Render Action Bar + Progress + Final Video Player */}
              <div className="rounded-2xl border border-amber-500/35 bg-[#111827] p-5 shadow-2xl">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 text-xs font-bold text-cyan-400">
                      <span>{activeEp.brand_name}</span>
                      <span>•</span>
                      <span>{activeEp.episode_code}</span>
                      <span>•</span>
                      <span>{activeEp.scenes.length} cảnh ({totalWords} từ ≈ {Math.round(totalWords / 4.1)}s)</span>
                    </div>
                    <input
                      value={activeEp.title}
                      onChange={(e) => setActiveEp({ ...activeEp, title: e.target.value })}
                      className="mt-1 w-full bg-transparent text-lg font-black text-white focus:outline-none"
                    />
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      value={fps}
                      onChange={(e) => setFps(Number(e.target.value))}
                      className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-bold text-slate-200"
                    >
                      <option value={30}>30 FPS (Nhanh ~2p)</option>
                      <option value={60}>60 FPS (Mượt ~4p)</option>
                    </select>
                    <button
                      type="button"
                      onClick={() => saveActiveEpisode()}
                      disabled={isSaving}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-bold text-slate-200 hover:border-slate-500"
                    >
                      <Save className="h-3.5 w-3.5" />
                      {isSaving ? "Đang lưu..." : "Lưu"}
                    </button>
                    <button
                      type="button"
                      onClick={handleStartRender}
                      disabled={activeEp.status === "RENDERING"}
                      className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-amber-500 to-yellow-400 px-5 py-2.5 text-sm font-black text-slate-950 shadow-lg shadow-amber-500/20 hover:brightness-110 disabled:opacity-50"
                    >
                      {activeEp.status === "RENDERING" ? (
                        <>
                          <RefreshCw className="h-4 w-4 animate-spin" />
                          Đang xuất {activeEp.progress}%
                        </>
                      ) : (
                        <>
                          <Film className="h-4 w-4" />
                          Xuất Video MP4
                        </>
                      )}
                    </button>
                  </div>
                </div>

                {/* Live Progress Bar */}
                {activeEp.status === "RENDERING" && (
                  <div className="mt-4">
                    <div className="mb-1.5 flex justify-between text-xs font-semibold">
                      <span className="text-cyan-300">{activeEp.step_message}</span>
                      <span className="text-amber-400">{activeEp.progress}%</span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-amber-400 transition-all duration-500"
                        style={{ width: `${Math.max(4, activeEp.progress)}%` }}
                      />
                    </div>
                  </div>
                )}

                {activeEp.status === "FAILED" && activeEp.error && (
                  <div className="mt-4 rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
                    <strong>Lỗi dựng video:</strong> {activeEp.error}
                  </div>
                )}

                {/* Final Rendered Output Player + Download + Copy TikTok Kit */}
                {activeEp.status === "COMPLETED" && activeEp.video_url && (
                  <div className="mt-5 grid grid-cols-1 gap-5 rounded-2xl border border-emerald-500/35 bg-slate-950/90 p-4 md:grid-cols-12">
                    <div className="flex justify-center md:col-span-5">
                      <video
                        key={activeEp.video_url}
                        src={activeEp.video_url}
                        controls
                        playsInline
                        className="max-h-[430px] rounded-xl border border-slate-700 bg-black shadow-2xl"
                      />
                    </div>
                    <div className="flex flex-col justify-between space-y-4 md:col-span-7">
                      <div className="space-y-3">
                        <div className="flex flex-wrap gap-2">
                          <a
                            href={activeEp.video_url}
                            download={`HOSOVIMO_${activeEp.id}.mp4`}
                            className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-xs font-black text-slate-950 hover:brightness-110"
                          >
                            <Download className="h-4 w-4" />
                            Tải Video MP4
                          </a>
                          {activeEp.thumb_url && (
                            <a
                              href={activeEp.thumb_url}
                              download={`HOSOVIMO_${activeEp.id}_THUMB.jpg`}
                              className="inline-flex items-center gap-2 rounded-xl border border-cyan-500/50 bg-cyan-500/10 px-4 py-2.5 text-xs font-bold text-cyan-300 hover:bg-cyan-500/20"
                            >
                              <Download className="h-4 w-4" />
                              Tải Ảnh Bìa 3:4
                            </a>
                          )}
                        </div>

                        <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3">
                          <div className="mb-1 flex items-center justify-between">
                            <span className="text-[11px] font-bold uppercase text-amber-400">Caption đăng TikTok</span>
                            <button
                              type="button"
                              onClick={() => copyText("cap", activeEp.tiktok_caption)}
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-cyan-300 hover:text-white"
                            >
                              {copiedKey === "cap" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                              {copiedKey === "cap" ? "Đã copy" : "Copy"}
                            </button>
                          </div>
                          <p className="text-xs leading-relaxed text-slate-200">{activeEp.tiktok_caption}</p>
                        </div>

                        <div className="rounded-xl border border-slate-800 bg-slate-900/90 p-3">
                          <div className="mb-1 flex items-center justify-between">
                            <span className="text-[11px] font-bold uppercase text-cyan-400">Bình luận ghim 2 phe</span>
                            <button
                              type="button"
                              onClick={() => copyText("pin", activeEp.pinned_comment)}
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-cyan-300 hover:text-white"
                            >
                              {copiedKey === "pin" ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                              {copiedKey === "pin" ? "Đã copy" : "Copy"}
                            </button>
                          </div>
                          <p className="text-xs leading-relaxed text-slate-200">{activeEp.pinned_comment}</p>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Cover Thumbnail Editor */}
              <div className="grid grid-cols-1 gap-5 rounded-2xl border border-slate-800 bg-[#111827]/90 p-5 md:grid-cols-12">
                <div className="flex flex-col items-center md:col-span-4">
                  {activeEp.thumb_url ? (
                    <img
                      src={activeEp.thumb_url}
                      alt="Cover preview"
                      className="max-h-[300px] rounded-xl border border-slate-700 shadow-lg"
                    />
                  ) : (
                    <div className="flex h-[260px] w-[146px] items-center justify-center rounded-xl border border-slate-800 bg-slate-950 text-xs text-slate-500">
                      Chưa có bìa
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={handleRefreshThumb}
                    disabled={isUpdatingThumb}
                    className="mt-2.5 inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs font-bold text-cyan-300 hover:bg-cyan-500/20"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${isUpdatingThumb ? "animate-spin" : ""}`} />
                    Vẽ lại ảnh bìa (0,5s)
                  </button>
                </div>

                <div className="space-y-3 md:col-span-8">
                  <h3 className="text-xs font-extrabold uppercase tracking-wider text-amber-400">
                    2. Chỉnh Ảnh Bìa 3:4 Chuẩn TikTok
                  </h3>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-400">Dòng vàng chính</label>
                      <input
                        value={activeEp.cover?.line1 || ""}
                        onChange={(e) =>
                          setActiveEp({ ...activeEp, cover: { ...activeEp.cover, line1: e.target.value } })
                        }
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-bold text-amber-300"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-400">Dòng trắng số liệu</label>
                      <input
                        value={activeEp.cover?.line2 || ""}
                        onChange={(e) =>
                          setActiveEp({ ...activeEp, cover: { ...activeEp.cover, line2: e.target.value } })
                        }
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-bold text-white"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-400">Thanh đỏ Hook</label>
                      <input
                        value={activeEp.cover?.red_bar || ""}
                        onChange={(e) =>
                          setActiveEp({ ...activeEp, cover: { ...activeEp.cover, red_bar: e.target.value } })
                        }
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-bold text-red-300"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-semibold text-slate-400">Thanh số liệu đáy</label>
                      <input
                        value={activeEp.cover?.bottom_ticker || ""}
                        onChange={(e) =>
                          setActiveEp({ ...activeEp, cover: { ...activeEp.cover, bottom_ticker: e.target.value } })
                        }
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs font-bold text-cyan-300"
                      />
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {[0, 1, 2].map((pi) => (
                      <div key={pi}>
                        <label className="mb-1 block text-[10px] font-semibold text-slate-500">
                          Đạo cụ bìa #{pi + 1}
                        </label>
                        <select
                          value={(activeEp.cover?.props || ["condo", "gold", "compass"])[pi] || "compass"}
                          onChange={(e) => {
                            const next = [...(activeEp.cover?.props || ["condo", "gold", "compass"])];
                            next[pi] = e.target.value;
                            setActiveEp({ ...activeEp, cover: { ...activeEp.cover, props: next } });
                          }}
                          className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-200"
                        >
                          {(meta?.props || []).map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* 9-Scene Script & Visual Choreography Editor */}
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h3 className="flex items-center gap-2 text-sm font-extrabold uppercase tracking-wider text-cyan-400">
                    <Mic className="h-4 w-4 text-amber-400" />
                    3. Duyệt & Sửa 9 Cảnh (Tự chia 3 khối giọng Hà Nội)
                  </h3>
                  <span className="text-xs text-slate-400">Nhớ sửa lời đọc viết rõ số để phát âm tự nhiên</span>
                </div>

                {activeEp.scenes.map((sc, idx) => {
                  const wc = (sc.narration || "").trim().split(/\s+/).filter(Boolean).length;
                  return (
                    <div
                      key={idx}
                      className="rounded-2xl border border-slate-800 bg-[#111827]/90 p-4 transition hover:border-slate-700"
                    >
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
                        <div className="flex items-center gap-2">
                          <span className="rounded-lg bg-amber-500/20 px-2.5 py-1 text-xs font-black text-amber-400">
                            CẢNH {String(idx + 1).padStart(2, "0")}
                          </span>
                          <span className="rounded-md bg-slate-800 px-2 py-0.5 text-[11px] font-semibold text-slate-300">
                            Khối giọng {idx < 3 ? 1 : idx < 6 ? 2 : 3} · {wc} từ
                          </span>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <select
                            value={sc.template}
                            onChange={(e) => updateScene(idx, { template: e.target.value })}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-semibold text-cyan-300"
                          >
                            {(meta?.templates || []).map((t) => (
                              <option key={t.id} value={t.id}>
                                {t.label}
                              </option>
                            ))}
                          </select>
                          <select
                            value={sc.prop}
                            onChange={(e) => updateScene(idx, { prop: e.target.value })}
                            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs font-semibold text-amber-300"
                          >
                            {(meta?.props || []).map((p) => (
                              <option key={p.id} value={p.id}>
                                Đạo cụ: {p.label}
                              </option>
                            ))}
                          </select>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                        <div>
                          <label className="mb-1 block text-[11px] text-slate-400">Tiêu đề dòng 1</label>
                          <input
                            value={sc.headline1 || ""}
                            onChange={(e) => updateScene(idx, { headline1: e.target.value })}
                            className="w-full rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs font-bold text-white"
                          />
                        </div>
                        <div>
                          <label className="mb-1 block text-[11px] text-slate-400">Tiêu đề dòng 2</label>
                          <input
                            value={sc.headline2 || ""}
                            onChange={(e) => updateScene(idx, { headline2: e.target.value })}
                            className="w-full rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs font-bold text-amber-300"
                          />
                        </div>
                        <div>
                          <label className="mb-1 block text-[11px] text-slate-400">Con số nổi bật</label>
                          <input
                            value={sc.hero_stat || ""}
                            onChange={(e) => updateScene(idx, { hero_stat: e.target.value })}
                            className="w-full rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs font-black text-cyan-300"
                          />
                        </div>
                      </div>

                      <div className="mt-3">
                        <label className="mb-1 block text-[11px] font-semibold text-amber-300">
                          Lời đọc Voiceover (Giọng nam Hà Nội)
                        </label>
                        <textarea
                          rows={2}
                          value={sc.narration || ""}
                          onChange={(e) => updateScene(idx, { narration: e.target.value })}
                          className="w-full rounded-lg border border-slate-700/80 bg-slate-950 p-2.5 text-sm leading-relaxed text-slate-100 focus:border-amber-400 focus:outline-none"
                        />
                      </div>

                      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
                        {[0, 1, 2].map((ii) => {
                          const it = (sc.items || [])[ii] || { label: "", value: "", sub: "" };
                          return (
                            <div key={ii} className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                              <input
                                value={it.label || ""}
                                placeholder={`Nhãn số liệu #${ii + 1}`}
                                onChange={(e) => updateSceneItem(idx, ii, { label: e.target.value })}
                                className="mb-1 w-full bg-transparent text-[11px] font-semibold text-slate-400 focus:text-white focus:outline-none"
                              />
                              <input
                                value={it.value || ""}
                                placeholder="Giá trị"
                                onChange={(e) => updateSceneItem(idx, ii, { value: e.target.value })}
                                className="w-full bg-transparent text-xs font-black text-amber-300 focus:outline-none"
                              />
                            </div>
                          );
                        })}
                      </div>

                      <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                        <input
                          value={sc.callout || ""}
                          placeholder="Câu chốt ngắn hiển thị trong thẻ"
                          onChange={(e) => updateScene(idx, { callout: e.target.value })}
                          className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-300"
                        />
                        <input
                          value={sc.source || ""}
                          placeholder="Nguồn trích dẫn (VD: GSO, Savills • 2026)"
                          onChange={(e) => updateScene(idx, { source: e.target.value })}
                          className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-400"
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </section>
      </main>
    </div>
  );
}
