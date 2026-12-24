"use client";

import React, { useEffect, useState, useCallback, useRef } from "react";
import {
  Sparkles,
  Film,
  Download,
  Copy,
  Check,
  RefreshCw,
  Trash2,
  Mic,
  Volume2,
  Square,
  Save,
  LogOut,
  Clock,
  AlertCircle,
  SlidersHorizontal,
  Smartphone,
  ChevronDown,
  ChevronUp,
  Pin,
  Pencil,
  Plus,
  Wand2,
  X,
  Gauge,
  FolderKanban,
  Flame,
  BookOpen,
  Ban,
  ArrowUpRight,
} from "lucide-react";
import { API_BASE_URL } from "@/lib/api";

interface SceneItem {
  label: string;
  value: string;
  sub?: string;
  weight?: number;
  cue?: string;
}

interface StudioScene {
  id: number;
  template: string;
  visual_query?: string;
  visual_type?: string;
  transition?: string;
  kicker: string;
  headline1: string;
  headline2: string;
  hero_stat: string;
  hero_cue?: string;
  callout: string;
  source: string;
  prop: string;
  prop2?: string;
  items: SceneItem[];
  narration: string;
}

interface StudioCover {
  line1: string;
  line2: string;
  red_bar: string;
  bottom_ticker: string;
  props: string[];
}

interface RefAnalysis {
  url: string;
  platform: string;
  author: string;
  title: string;
  fetched: boolean;
  style_dna: {
    summary: string;
    hook_style: string;
    pacing: string;
    tone: string;
    recommended_theme: string;
    recommended_voice: string;
    suggested_broll_query: string;
  };
}

interface StyleIdea {
  id: string;
  title: string;
  domain: string;
  viral_hook: string;
  viral_score: number;
  viral_reason: string;
  key_data: string[];
  sources: string[];
  prompt: string;
  grounded?: boolean;
  status: "fresh" | "used" | "dismissed";
  episode_id?: string | null;
  created_at?: number;
  used_at?: number | null;
}

interface SavedStyleProfile {
  id: string;
  name: string;
  is_default: boolean;
  source_url: string;
  platform: string;
  author: string;
  title: string;
  summary: string;
  hook_style: string;
  pacing: string;
  tone: string;
  custom_instructions: string;
  voice_key: string;
  frame_style: string;
  default_fps?: number;
  brand_name: string;
  location_preset: string;
  idea_bank?: StyleIdea[];
  created_at?: number;
  updated_at?: number;
}

interface StudioEpisode {
  id: string;
  title: string;
  brand_name: string;
  location_preset: string;
  broll_query: string;
  topic?: string;
  reference_url?: string;
  reference_style?: RefAnalysis | null;
  style_profile_id?: string;
  style_profile_name?: string;
  voice_key: string;
  frame_style: string;
  edit_style?: string;
  fps?: number;
  tiktok_caption: string;
  pinned_comment: string;
  status: "DRAFT" | "RENDERING" | "COMPLETED" | "FAILED";
  progress: number;
  step_message: string;
  video_url?: string | null;
  thumb_url?: string | null;
  error?: string | null;
  cover: StudioCover;
  scenes: StudioScene[];
  updated_at?: number;
}

interface EpisodeSummary {
  id: string;
  title: string;
  brand_name?: string;
  voice_key?: string;
  fps?: number;
  style_profile_id?: string;
  style_profile_name?: string;
  status: string;
  progress: number;
  video_url?: string | null;
  thumb_url?: string | null;
  updated_at: number;
}

interface StudioMeta {
  voices: Array<{ id: string; label: string; desc: string; preview_url: string }>;
  themes: Array<{ id: string; label: string; hex: string }>;
  frame_styles: Array<{ id: string; label: string; desc: string }>;
  edit_styles?: Array<{ id: string; label: string; desc: string }>;
  locations: Array<{ id: string; label: string }>;
  props: Array<{ id: string; label: string }>;
  templates: Array<{ id: string; label: string }>;
  starters: Array<{
    title: string;
    location: string;
    broll_query: string;
    reference_url?: string;
    theme_id?: string;
    topic: string;
  }>;
}

async function apiJson<T = any>(url: string, init: RequestInit | undefined, fallbackErr: string): Promise<T> {
  const res = await fetch(url, init);
  if (res.status === 401) {
    if (typeof window !== "undefined") {
      window.location.href = "/_auth/login";
    }
    throw new Error("Phiên đăng nhập đã hết hạn — đang chuyển sang trang đăng nhập.");
  }
  const ct = (res.headers.get("content-type") || "").toLowerCase();
  let data: any = null;
  if (ct.includes("application/json")) {
    try {
      data = await res.json();
    } catch {
      data = null;
    }
  } else {
    const txt = await res.text().catch(() => "");
    try {
      data = txt ? JSON.parse(txt) : null;
    } catch {
      data = null;
    }
    if (!res.ok && !data) {
      throw new Error(`${fallbackErr} (HTTP ${res.status})`);
    }
  }
  if (!res.ok) {
    const detail = data?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail) && detail[0]?.msg
        ? String(detail[0].msg)
        : `${fallbackErr} (HTTP ${res.status})`;
    throw new Error(msg);
  }
  return data as T;
}

export default function UniversalVideoStudioPage() {
  const [meta, setMeta] = useState<StudioMeta | null>(null);
  const [healthOk, setHealthOk] = useState<boolean | null>(null);
  const [episodes, setEpisodes] = useState<EpisodeSummary[]>([]);

  // Core simple inputs + Pinned Styles
  const [savedStyles, setSavedStyles] = useState<SavedStyleProfile[]>([]);
  const [activeStyleId, setActiveStyleId] = useState<string | null>(null);
  const [editingStyle, setEditingStyle] = useState<SavedStyleProfile | null>(null);
  const [styleFeedback, setStyleFeedback] = useState("");
  const [isRefiningStyle, setIsRefiningStyle] = useState(false);
  const [isSavingStyle, setIsSavingStyle] = useState(false);
  const [styleNotice, setStyleNotice] = useState<string | null>(null);

  // Per-style Viral Idea Bank state
  const [showIdeaBank, setShowIdeaBank] = useState(true);
  const [ideaTab, setIdeaTab] = useState<"fresh" | "used">("fresh");
  const [ideaFocus, setIdeaFocus] = useState("");
  const [isGeneratingIdeas, setIsGeneratingIdeas] = useState(false);
  const [activeIdeaId, setActiveIdeaId] = useState<string | null>(null);
  const [activeIdeaTitle, setActiveIdeaTitle] = useState<string>("");
  const promptBoxRef = useRef<HTMLTextAreaElement | null>(null);

  const [referenceUrl, setReferenceUrl] = useState("");
  const [refAnalysis, setRefAnalysis] = useState<RefAnalysis | null>(null);
  const [isAnalyzingRef, setIsAnalyzingRef] = useState(false);
  const [topic, setTopic] = useState("");
  const [voiceKey, setVoiceKey] = useState("north_male");
  const [frameStyle, setFrameStyle] = useState("tiktok_frame");
  const [fps, setFps] = useState<number>(60);

  // Optional advanced inputs (collapsed by default)
  const [brandName, setBrandName] = useState("");
  const [locationPreset, setLocationPreset] = useState("hanoi_center");

  // Recent projects style manager
  const [projectGroupByStyle, setProjectGroupByStyle] = useState<boolean>(true);
  const [projectStyleFilter, setProjectStyleFilter] = useState<string>("ALL");

  // Active project state
  const [activeEp, setActiveEp] = useState<StudioEpisode | null>(null);
  const [openSceneIdx, setOpenSceneIdx] = useState<number | null>(0);
  const [showTikTokOverlay, setShowTikTokOverlay] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);
  const [isStartingRender, setIsStartingRender] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isUpdatingThumb, setIsUpdatingThumb] = useState(false);
  const [thumbRetry, setThumbRetry] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Audio preview player for 2 Northern Vietnamese voices
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playingVoice, setPlayingVoice] = useState<string | null>(null);

  const toggleVoicePreview = (id: string, previewUrl: string) => {
    if (playingVoice === id && audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      setPlayingVoice(null);
      return;
    }
    if (audioRef.current) {
      audioRef.current.pause();
    }
    const audio = new Audio(`${API_BASE_URL}${previewUrl}`);
    audioRef.current = audio;
    setPlayingVoice(id);
    audio.onended = () => setPlayingVoice(null);
    audio.onerror = () => setPlayingVoice(null);
    audio.play().catch(() => setPlayingVoice(null));
  };

  const applyStyleToForm = useCallback((st: SavedStyleProfile) => {
    setActiveStyleId(st.id);
    if (st.voice_key) setVoiceKey(st.voice_key);
    if (st.frame_style) setFrameStyle(st.frame_style);
    if (st.default_fps) setFps(st.default_fps);
    setBrandName(st.brand_name || "");
    if (st.location_preset) setLocationPreset(st.location_preset);
    if (st.source_url) setReferenceUrl(st.source_url);
    setRefAnalysis(null);
  }, []);

  const flashStyleNotice = (msg: string) => {
    setStyleNotice(msg);
    setTimeout(() => setStyleNotice((cur) => (cur === msg ? null : cur)), 3200);
  };

  const loadStyles = useCallback(async (autoSelectDefault = false) => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/styles`, { cache: "no-store" });
      if (res.ok) {
        const data = await res.json();
        const list: SavedStyleProfile[] = data.styles || [];
        setSavedStyles(list);
        if (autoSelectDefault && list.length > 0) {
          const def = list.find((s) => s.is_default) || list[0];
          applyStyleToForm(def);
        }
      }
    } catch {
      /* ignore */
    }
  }, [applyStyleToForm]);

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
          const m: StudioMeta = await mRes.json();
          setMeta(m);
        }
        setHealthOk(hRes.ok);
      } catch {
        setHealthOk(false);
      }
      loadStyles(true);
      loadEpisodes();
    })();
    return () => {
      if (audioRef.current) audioRef.current.pause();
    };
  }, [loadEpisodes, loadStyles]);

  useEffect(() => {
    setThumbRetry(0);
  }, [activeEp?.thumb_url]);

  // Poll while rendering
  useEffect(() => {
    if (!activeEp || activeEp.status !== "RENDERING") return;
    const timer = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/v1/hosovimo/episodes/${activeEp.id}`, { cache: "no-store" });
        if (res.ok) {
          const updated: StudioEpisode = await res.json();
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

  const handleAnalyzeReference = async () => {
    const clean = referenceUrl.trim();
    if (!clean) return;
    setErrorMsg(null);
    setIsAnalyzingRef(true);
    try {
      const data = await apiJson<any>(
        `${API_BASE_URL}/api/v1/hosovimo/analyze-reference`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: clean, auto_save: true }),
        },
        "Không phân tích được link mẫu."
      );
      if (data.saved_style) {
        const saved: SavedStyleProfile = data.saved_style;
        await loadStyles(false);
        applyStyleToForm(saved);
        setEditingStyle(null);
        flashStyleNotice(`Đã học & ghim phong cách "${saved.name}" lên trang!`);
      } else {
        setRefAnalysis(data);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi phân tích link mẫu.");
    } finally {
      setIsAnalyzingRef(false);
    }
  };

  const handleCreateCustomStyle = async () => {
    setErrorMsg(null);
    setIsSavingStyle(true);
    try {
      const created = await apiJson<SavedStyleProfile>(
        `${API_BASE_URL}/api/v1/hosovimo/styles`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: brandName.trim() || `Phong cách #${savedStyles.length + 1}`,
            is_default: true,
            source_url: referenceUrl.trim(),
            summary: refAnalysis?.style_dna?.summary || "Phong cách kể chuyện phân tích sắc bén, số liệu rõ ràng, cắt cảnh nhanh 9 nhịp.",
            hook_style: refAnalysis?.style_dna?.hook_style || "Mở thẳng vào con số gây sốc hoặc câu hỏi đắt giá trong 3 giây đầu",
            pacing: refAnalysis?.style_dna?.pacing || "Nhanh, gãy gọn, mỗi cảnh 1 ý chính + con số nổi bật",
            tone: refAnalysis?.style_dna?.tone || "Tự nhiên, sắc bén, gần gũi như người chia sẻ thật",
            custom_instructions: "",
            voice_key: voiceKey,
            frame_style: frameStyle,
            default_fps: fps,
            brand_name: brandName.trim(),
            location_preset: locationPreset,
          }),
        },
        "Không tạo được phong cách."
      );
      await loadStyles(false);
      applyStyleToForm(created);
      setEditingStyle(created);
      flashStyleNotice(`Đã ghim "${created.name}" — bạn có thể tùy chỉnh thêm bên dưới!`);
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi tạo phong cách.");
    } finally {
      setIsSavingStyle(false);
    }
  };

  const handleSaveEditedStyle = async () => {
    if (!editingStyle) return;
    setErrorMsg(null);
    setIsSavingStyle(true);
    try {
      const updated = await apiJson<SavedStyleProfile>(
        `${API_BASE_URL}/api/v1/hosovimo/styles/${editingStyle.id}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: editingStyle.name,
            is_default: editingStyle.is_default,
            source_url: editingStyle.source_url,
            summary: editingStyle.summary,
            hook_style: editingStyle.hook_style,
            pacing: editingStyle.pacing,
            tone: editingStyle.tone,
            custom_instructions: editingStyle.custom_instructions,
            voice_key: editingStyle.voice_key,
            frame_style: editingStyle.frame_style,
            default_fps: editingStyle.default_fps || 60,
            brand_name: editingStyle.brand_name,
            location_preset: editingStyle.location_preset,
          }),
        },
        "Không lưu được phong cách."
      );
      await loadStyles(false);
      applyStyleToForm(updated);
      setEditingStyle(null);
      flashStyleNotice(`Đã lưu tùy chỉnh "${updated.name}" — AI sẽ áp dụng đồng bộ các video sau!`);
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi lưu phong cách.");
    } finally {
      setIsSavingStyle(false);
    }
  };

  const handleRefineStyleWithAI = async () => {
    if (!editingStyle || styleFeedback.trim().length < 3) return;
    setErrorMsg(null);
    setIsRefiningStyle(true);
    try {
      await apiJson(
        `${API_BASE_URL}/api/v1/hosovimo/styles/${editingStyle.id}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: editingStyle.name,
            summary: editingStyle.summary,
            hook_style: editingStyle.hook_style,
            pacing: editingStyle.pacing,
            tone: editingStyle.tone,
            custom_instructions: editingStyle.custom_instructions,
            voice_key: editingStyle.voice_key,
            frame_style: editingStyle.frame_style,
            default_fps: editingStyle.default_fps || 60,
            brand_name: editingStyle.brand_name,
            location_preset: editingStyle.location_preset,
          }),
        },
        "Không lưu được chỉnh sửa tạm trước khi gọi AI."
      );
      const refined = await apiJson<SavedStyleProfile>(
        `${API_BASE_URL}/api/v1/hosovimo/styles/${editingStyle.id}/refine`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ feedback: styleFeedback.trim() }),
        },
        "AI chưa cập nhật được phong cách."
      );
      setStyleFeedback("");
      setEditingStyle(refined);
      await loadStyles(false);
      applyStyleToForm(refined);
      flashStyleNotice("AI đã hiểu yêu cầu, cập nhật DNA phong cách & lưu lại!");
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi nhờ AI chỉnh phong cách.");
    } finally {
      setIsRefiningStyle(false);
    }
  };

  const handleSetDefaultStyle = async (st: SavedStyleProfile) => {
    setErrorMsg(null);
    try {
      const updated = await apiJson<SavedStyleProfile>(
        `${API_BASE_URL}/api/v1/hosovimo/styles/${st.id}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ is_default: true }),
        },
        "Không ghim được phong cách mặc định."
      );
      await loadStyles(false);
      applyStyleToForm(updated);
      flashStyleNotice(`Đã ghim "${updated.name}" làm phong cách mặc định!`);
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi ghim mặc định.");
    }
  };

  const handleDeleteStyle = async (st: SavedStyleProfile) => {
    setErrorMsg(null);
    try {
      const data = await apiJson<{ styles?: SavedStyleProfile[] }>(
        `${API_BASE_URL}/api/v1/hosovimo/styles/${st.id}`,
        { method: "DELETE" },
        "Không xóa được phong cách."
      );
      const nextList: SavedStyleProfile[] = data.styles || [];
      setSavedStyles(nextList);
      if (editingStyle?.id === st.id) setEditingStyle(null);
      if (activeStyleId === st.id) {
        if (nextList.length > 0) {
          applyStyleToForm(nextList[0]);
        } else {
          setActiveStyleId(null);
        }
      }
      flashStyleNotice(`Đã xóa phong cách "${st.name}".`);
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi xóa phong cách.");
    }
  };

  const activeStyle = savedStyles.find((s) => s.id === activeStyleId) || null;
  const activeIdeaBank = activeStyle?.idea_bank || [];
  const freshIdeas = activeIdeaBank.filter((it) => it.status === "fresh");
  const usedIdeas = activeIdeaBank.filter((it) => it.status === "used");
  const dismissedCount = activeIdeaBank.filter((it) => it.status === "dismissed").length;

  const handleGenerateIdeas = async () => {
    if (!activeStyle) return;
    setErrorMsg(null);
    setIsGeneratingIdeas(true);
    try {
      const data = await apiJson<any>(
        `${API_BASE_URL}/api/v1/hosovimo/styles/${activeStyle.id}/ideas/generate`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ count: 5, focus_area: ideaFocus.trim() }),
        },
        "Không nghiên cứu được ý tưởng mới."
      );
      if (data.style) {
        setSavedStyles((prev) => prev.map((s) => (s.id === data.style.id ? data.style : s)));
      } else {
        await loadStyles(false);
      }
      setIdeaTab("fresh");
      setShowIdeaBank(true);
      const nAdded = (data.added || []).length;
      flashStyleNotice(
        nAdded > 0
          ? `Đã nghiên cứu & đề xuất ${nAdded} ý tưởng viral mới (${data.grounded ? "có tìm kiếm số liệu thực tế" : "tổng hợp đa ngành"}, đã lọc trùng 100%)!`
          : "Không có ý mới hợp lệ đợt này — hãy thử nhập lĩnh vực đào sâu rồi bấm lại."
      );
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi AI nghiên cứu ý tưởng.");
    } finally {
      setIsGeneratingIdeas(false);
    }
  };

  const handleUseIdea = (idea: StyleIdea) => {
    setTopic(idea.prompt);
    setActiveIdeaId(idea.id);
    setActiveIdeaTitle(idea.title);
    flashStyleNotice(`Đã nạp ý tưởng "${idea.title.slice(0, 55)}" vào ô Prompt — bấm Tạo Kịch Bản & Ảnh Bìa ngay!`);
    setTimeout(() => {
      promptBoxRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
      promptBoxRef.current?.focus();
    }, 80);
  };

  const handleUpdateIdeaStatus = async (idea: StyleIdea, status: "dismissed" | "used" | "fresh") => {
    if (!activeStyle) return;
    setErrorMsg(null);
    try {
      const data = await apiJson<{ style?: SavedStyleProfile }>(
        `${API_BASE_URL}/api/v1/hosovimo/styles/${activeStyle.id}/ideas/${idea.id}/status`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status }),
        },
        "Không cập nhật được trạng thái ý tưởng."
      );
      if (data.style) {
        setSavedStyles((prev) => prev.map((s) => (s.id === data.style!.id ? data.style! : s)));
      }
      if (activeIdeaId === idea.id && status !== "fresh") {
        setActiveIdeaId(null);
        setActiveIdeaTitle("");
      }
      if (status === "dismissed") {
        flashStyleNotice("Đã ẩn ý tưởng này & chặn vĩnh viễn không gợi ý lại.");
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi cập nhật ý tưởng.");
    }
  };

  const handleGenerateScript = async (e: React.FormEvent) => {
    e.preventDefault();
    if (topic.trim().length < 10) {
      setErrorMsg("Nhập ý tưởng / prompt của bạn (tối thiểu 10 ký tự).");
      return;
    }
    setErrorMsg(null);
    setIsGenerating(true);
    try {
      const data = await apiJson<StudioEpisode>(
        `${API_BASE_URL}/api/v1/hosovimo/generate-script`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            topic,
            style_profile_id: activeStyleId || undefined,
            source_idea_id: activeIdeaId || undefined,
            reference_url: referenceUrl.trim(),
            reference_style: !activeStyleId ? refAnalysis || undefined : undefined,
            voice_key: voiceKey,
            frame_style: frameStyle,
            fps,
            brand_name: brandName.trim(),
            location_preset: locationPreset,
          }),
        },
        "Không tạo được kịch bản."
      );
      setActiveEp(data);
      if (data.reference_style && !activeStyleId) setRefAnalysis(data.reference_style);
      setActiveIdeaId(null);
      setActiveIdeaTitle("");
      setOpenSceneIdx(0);
      loadEpisodes();
      if (activeStyleId) loadStyles(false);
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi gọi AI viết kịch bản.");
    } finally {
      setIsGenerating(false);
    }
  };

  const openEpisode = async (id: string) => {
    setErrorMsg(null);
    try {
      const ep = await apiJson<StudioEpisode>(
        `${API_BASE_URL}/api/v1/hosovimo/episodes/${id}`,
        { cache: "no-store" },
        "Không mở được dự án."
      );
      setActiveEp(ep);
      if (ep.fps && [30, 60, 120].includes(ep.fps)) setFps(ep.fps);
      setOpenSceneIdx(0);
    } catch (err: any) {
      setErrorMsg(err?.message || "Không mở được dự án.");
    }
  };

  const saveActiveEpisode = async (epToSave?: StudioEpisode) => {
    const ep = epToSave || activeEp;
    if (!ep) return null;
    setIsSaving(true);
    try {
      const saved = await apiJson<StudioEpisode>(
        `${API_BASE_URL}/api/v1/hosovimo/episodes/${ep.id}`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(ep),
        },
        "Lưu thất bại."
      );
      setActiveEp(saved);
      loadEpisodes();
      return saved;
    } catch (err: any) {
      setErrorMsg(err?.message || "Lưu thất bại.");
      return null;
    } finally {
      setIsSaving(false);
    }
  };

  const handleRefreshThumb = async (overrideEp?: StudioEpisode) => {
    const target = overrideEp || activeEp;
    if (!target) return;
    setErrorMsg(null);
    setIsUpdatingThumb(true);
    try {
      const saved = await saveActiveEpisode(target);
      if (!saved) return;
      const updated = await apiJson<StudioEpisode>(
        `${API_BASE_URL}/api/v1/hosovimo/episodes/${saved.id}/preview-thumb`,
        { method: "POST" },
        "Không cập nhật được ảnh bìa."
      );
      setActiveEp(updated);
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi cập nhật ảnh bìa.");
    } finally {
      setIsUpdatingThumb(false);
    }
  };

  const handleStartRender = async (force = false) => {
    if (!activeEp || isStartingRender) return;
    setErrorMsg(null);
    setIsStartingRender(true);
    try {
      const saved = await saveActiveEpisode(activeEp);
      if (!saved) return;
      const queued = await apiJson<StudioEpisode>(
        `${API_BASE_URL}/api/v1/hosovimo/episodes/${saved.id}/render`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ fps, force }),
        },
        "Không thể bắt đầu xuất video."
      );
      setActiveEp(queued);
      loadEpisodes();
    } catch (err: any) {
      setErrorMsg(err?.message || "Không thể bắt đầu xuất video.");
    } finally {
      setIsStartingRender(false);
    }
  };

  const handleDeleteEpisode = async (id: string) => {
    setErrorMsg(null);
    try {
      await apiJson(
        `${API_BASE_URL}/api/v1/hosovimo/episodes/${id}`,
        { method: "DELETE" },
        "Không xóa được dự án."
      );
      if (activeEp?.id === id) setActiveEp(null);
      loadEpisodes();
    } catch (err: any) {
      setErrorMsg(err?.message || "Lỗi xóa dự án.");
    }
  };

  const copyText = (key: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 1800);
  };

  const updateScene = (idx: number, patch: Partial<StudioScene>) => {
    if (!activeEp) return;
    const next = [...activeEp.scenes];
    next[idx] = { ...next[idx], ...patch };
    setActiveEp({ ...activeEp, scenes: next });
  };

  const updateCover = (patch: Partial<StudioCover>) => {
    if (!activeEp) return;
    setActiveEp({ ...activeEp, cover: { ...activeEp.cover, ...patch } });
  };

  const voices = meta?.voices || [
    { id: "north_male", label: "Nam Miền Bắc (Hà Nội)", desc: "Ấm áp, sắc bén, kể chuyện cuốn", preview_url: "/api/v1/hosovimo/voice-preview/north_male" },
    { id: "north_female", label: "Nữ Miền Bắc (Hà Nội)", desc: "Trong trẻo, rõ chữ, truyền cảm", preview_url: "/api/v1/hosovimo/voice-preview/north_female" },
  ];
  const frameStyles = meta?.frame_styles || [
    { id: "tiktok_frame", label: "Khung TikTok chuẩn", desc: "Viền mảnh + thanh tiêu đề trên · không phụ đề" },
    { id: "minimal_clean", label: "Tối giản (không viền)", desc: "Toàn khung sạch sẽ, chỉ giữ tiến độ · không phụ đề" },
  ];
  const editStyles = (meta?.edit_styles || [
    { id: "cinematic_broll", label: "Điện Ảnh B-roll · Toàn màn hình", desc: "" },
    { id: "editorial_magazine", label: "Tạp Chí Sáng · Phóng sự Vox", desc: "" },
    { id: "kinetic_bold", label: "Đồ Họa Tương Phản · Nhịp cắt mạnh", desc: "" },
    { id: "intel_dossier", label: "Hồ Sơ Phân Tích · Dữ liệu sâu", desc: "" },
    { id: "clean_minimal", label: "Tối Giản Hiện Đại · Tinh gọn", desc: "" },
  ]).filter((es) => es.id !== "auto");
  const fpsOptions = [
    { value: 30, label: "30 FPS · Tiêu chuẩn", desc: "Mượt ổn định, xuất nhanh" },
    { value: 60, label: "60 FPS · Mượt TikTok", desc: "Chuyển động sắc nét (Khuyên dùng)" },
    { value: 120, label: "120 FPS · Siêu mượt", desc: "Cực mượt 24Hz đồ họa + 120 FPS" },
  ];

  // Build style groups for Recent Projects manager
  const epStyleGroupKey = (ep: EpisodeSummary) => {
    if (ep.style_profile_id) return `id:${ep.style_profile_id}`;
    if (ep.style_profile_name) return `name:${ep.style_profile_name}`;
    return "__NONE__";
  };
  const epStyleLabel = (ep: EpisodeSummary) => {
    if (ep.style_profile_id) {
      const match = savedStyles.find((s) => s.id === ep.style_profile_id);
      if (match) return match.name;
    }
    return ep.style_profile_name || "Tự do / Chưa gắn phong cách";
  };
  const styleFilterOptions = (() => {
    const map = new Map<string, { key: string; label: string; count: number; styleId?: string }>();
    for (const ep of episodes) {
      const key = epStyleGroupKey(ep);
      const cur = map.get(key);
      if (cur) {
        cur.count += 1;
      } else {
        map.set(key, {
          key,
          label: epStyleLabel(ep),
          count: 1,
          styleId: ep.style_profile_id || undefined,
        });
      }
    }
    return Array.from(map.values()).sort((a, b) => {
      if (a.key === "__NONE__") return 1;
      if (b.key === "__NONE__") return -1;
      return b.count - a.count;
    });
  })();
  const filteredEpisodes =
    projectStyleFilter === "ALL"
      ? episodes
      : episodes.filter((ep) => epStyleGroupKey(ep) === projectStyleFilter);
  const groupedEpisodes = (() => {
    const groups = new Map<string, { key: string; label: string; styleId?: string; items: EpisodeSummary[] }>();
    for (const ep of filteredEpisodes) {
      const key = epStyleGroupKey(ep);
      const cur = groups.get(key);
      if (cur) {
        cur.items.push(ep);
      } else {
        groups.set(key, {
          key,
          label: epStyleLabel(ep),
          styleId: ep.style_profile_id || undefined,
          items: [ep],
        });
      }
    }
    return Array.from(groups.values()).sort((a, b) => {
      if (a.key === "__NONE__") return 1;
      if (b.key === "__NONE__") return -1;
      const aDef = savedStyles.find((s) => s.id === a.styleId)?.is_default ? 1 : 0;
      const bDef = savedStyles.find((s) => s.id === b.styleId)?.is_default ? 1 : 0;
      if (aDef !== bDef) return bDef - aDef;
      return (b.items[0]?.updated_at || 0) - (a.items[0]?.updated_at || 0);
    });
  })();

  const totalWords = activeEp
    ? activeEp.scenes.reduce((acc, s) => acc + (s.narration || "").trim().split(/\s+/).filter(Boolean).length, 0)
    : 0;

  return (
    <div className="min-h-screen bg-[#0B1018] text-slate-100">
      {/* Clean Minimal Top Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0B1018]/92 backdrop-blur-md">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#F5A623] to-[#22D3EE] flex items-center justify-center text-[#0B1018] font-black text-sm">
              AI
            </div>
            <div>
              <div className="font-bold text-sm sm:text-base tracking-tight text-white leading-tight">
                AI Video Studio
              </div>
              <div className="text-[11px] text-slate-400 hidden sm:block">
                Dán link video mẫu + nhập ý tưởng → xuất video TikTok 9:16
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                healthOk
                  ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
                  : healthOk === false
                  ? "bg-red-500/10 text-red-300 border-red-500/30"
                  : "bg-slate-800 text-slate-400 border-slate-700"
              }`}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${healthOk ? "bg-emerald-400" : "bg-slate-500"}`} />
              {healthOk ? "Sẵn sàng" : healthOk === false ? "Mất kết nối" : "..."}
            </span>
            <a
              href="/_auth/logout"
              className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-white px-2.5 py-1.5 rounded-lg border border-slate-800 hover:border-slate-700 transition"
            >
              <LogOut className="w-3.5 h-3.5" />
              Thoát
            </a>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {errorMsg && (
          <div className="flex items-center gap-2.5 p-3.5 rounded-xl bg-red-500/10 border border-red-500/40 text-red-200 text-sm">
            <AlertCircle className="w-4 h-4 shrink-0 text-red-400" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* STEP 1: ULTRA-SIMPLE CREATE FORM */}
        <section className="rounded-2xl border border-slate-800 bg-[#101826] p-5 sm:p-6 shadow-2xl">
          <form onSubmit={handleGenerateScript} className="space-y-5">
            {/* 1. Pinned Styles + Learn from Reference Link */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300">
                  <Pin className="w-3.5 h-3.5 text-[#F5A623]" />
                  1. Phong cách đã ghim &amp; học từ link mẫu{" "}
                  <span className="text-slate-500 normal-case font-normal">(dán 1 lần, ghim vĩnh viễn để đồng bộ mọi video)</span>
                </label>
                <button
                  type="button"
                  disabled={isSavingStyle}
                  onClick={handleCreateCustomStyle}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 transition"
                >
                  <Plus className="w-3 h-3 text-[#F5A623]" />
                  Lưu cấu hình hiện tại thành phong cách
                </button>
              </div>

              {styleNotice && (
                <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-emerald-500/10 border border-emerald-500/35 text-emerald-300 text-xs font-medium">
                  <Check className="w-3.5 h-3.5 shrink-0" />
                  <span>{styleNotice}</span>
                </div>
              )}

              {/* Pinned Style Chips Bar */}
              {savedStyles.length > 0 && (
                <div className="flex flex-wrap items-center gap-2">
                  {savedStyles.map((st) => {
                    const selected = activeStyleId === st.id;
                    return (
                      <button
                        key={st.id}
                        type="button"
                        onClick={() => {
                          applyStyleToForm(st);
                          if (editingStyle && editingStyle.id !== st.id) setEditingStyle(null);
                        }}
                        className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-xl border text-xs font-semibold transition ${
                          selected
                            ? "border-[#F5A623] bg-[#F5A623]/15 text-white shadow-sm shadow-[#F5A623]/20"
                            : "border-slate-700/80 bg-[#0B1018] text-slate-300 hover:border-slate-500"
                        }`}
                      >
                        <Pin className={`w-3 h-3 ${st.is_default ? "text-[#F5A623]" : "text-slate-500"}`} />
                        <span className="max-w-[180px] truncate">{st.name}</span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800/90 text-slate-300 font-normal">
                          {st.voice_key === "north_female" ? "Nữ Bắc" : "Nam Bắc"} · {st.default_fps || 60}fps
                        </span>
                        {st.is_default && (
                          <span className="text-[10px] text-[#F5A623] font-bold">Mặc định</span>
                        )}
                      </button>
                    );
                  })}
                  <button
                    type="button"
                    onClick={() => {
                      setActiveStyleId(null);
                      setEditingStyle(null);
                    }}
                    className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl border text-xs transition ${
                      !activeStyleId
                        ? "border-cyan-400/70 bg-cyan-500/10 text-cyan-200 font-semibold"
                        : "border-slate-800 bg-[#0B1018] text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    Tự do (không áp mẫu)
                  </button>
                </div>
              )}

              {/* Paste Link Input -> Learn & Pin in 1 click */}
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  value={referenceUrl}
                  onChange={(e) => {
                    setReferenceUrl(e.target.value);
                    if (!e.target.value.trim()) setRefAnalysis(null);
                  }}
                  placeholder="Dán link TikTok, YouTube Shorts hoặc Reels mẫu để học & ghim mới (vd: https://www.tiktok.com/@...)"
                  className="flex-1 rounded-xl bg-[#0B1018] border border-slate-700/80 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-[#22D3EE] focus:outline-none"
                />
                <button
                  type="button"
                  disabled={!referenceUrl.trim() || isAnalyzingRef}
                  onClick={handleAnalyzeReference}
                  className="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-45 border border-slate-700 text-xs font-semibold text-cyan-300 transition shrink-0"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isAnalyzingRef ? "animate-spin" : ""}`} />
                  {isAnalyzingRef ? "Đang học & ghim..." : "Học & Ghim phong cách"}
                </button>
              </div>

              {/* Active Pinned Style Summary Card + Inline Customizer */}
              {activeStyle && (
                <div className="rounded-xl bg-[#0B1018] border border-[#F5A623]/40 p-3.5 space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="space-y-1 min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 text-xs font-bold text-[#F5A623]">
                          <Pin className="w-3.5 h-3.5" />
                          Đang đồng bộ: {activeStyle.name}
                        </span>
                        {activeStyle.author && (
                          <span className="text-[11px] text-cyan-300">{activeStyle.author}</span>
                        )}
                        {activeStyle.brand_name && (
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-200 border border-slate-700">
                            Kênh: {activeStyle.brand_name}
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-300 leading-relaxed">{activeStyle.summary}</p>
                      <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-400">
                        {activeStyle.hook_style && (
                          <span><strong className="text-slate-300">Hook:</strong> {activeStyle.hook_style}</span>
                        )}
                        {activeStyle.tone && (
                          <span><strong className="text-slate-300">Giọng điệu:</strong> {activeStyle.tone}</span>
                        )}
                      </div>
                      {activeStyle.custom_instructions && (
                        <div className="mt-1.5 px-2.5 py-1.5 rounded-lg bg-cyan-500/8 border border-cyan-500/25 text-[11px] text-cyan-200 whitespace-pre-line">
                          <strong className="text-cyan-300">Yêu cầu riêng AI đang nhớ:</strong> {activeStyle.custom_instructions}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() => setShowIdeaBank((v) => !v)}
                        className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold transition ${
                          showIdeaBank
                            ? "border-[#F5A623] bg-[#F5A623]/15 text-[#F5A623]"
                            : "border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200"
                        }`}
                      >
                        <Flame className="w-3 h-3" />
                        Kho ý tưởng ({freshIdeas.length})
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setEditingStyle(editingStyle?.id === activeStyle.id ? null : { ...activeStyle })
                        }
                        className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold transition ${
                          editingStyle?.id === activeStyle.id
                            ? "border-cyan-400 bg-cyan-500/15 text-cyan-200"
                            : "border-slate-700 bg-slate-800 hover:bg-slate-700 text-white"
                        }`}
                      >
                        <Pencil className="w-3 h-3" />
                        {editingStyle?.id === activeStyle.id ? "Đóng chỉnh" : "Tùy chỉnh phong cách"}
                      </button>
                      {!activeStyle.is_default && (
                        <button
                          type="button"
                          onClick={() => handleSetDefaultStyle(activeStyle)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-700 bg-slate-800 hover:bg-slate-700 text-[11px] text-[#F5A623] font-semibold"
                        >
                          <Pin className="w-3 h-3" />
                          Ghim mặc định
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleDeleteStyle(activeStyle)}
                        className="p-1.5 rounded-lg border border-slate-800 text-slate-400 hover:text-red-400 hover:border-red-500/40"
                        title="Xóa phong cách đã lưu"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {/* Expandable Style Customizer + AI Feedback Box */}
                  {editingStyle && editingStyle.id === activeStyle.id && (
                    <div className="pt-3 border-t border-slate-800 space-y-3">
                      {/* Natural-language AI Refine Box */}
                      <div className="rounded-xl bg-gradient-to-r from-cyan-500/10 to-[#F5A623]/10 border border-cyan-500/30 p-3 space-y-2">
                        <label className="flex items-center gap-1.5 text-[11px] font-bold text-cyan-300">
                          <Wand2 className="w-3.5 h-3.5" />
                          Nhắn AI chỉnh phong cách theo ý bạn (AI tự hiểu, cập nhật DNA &amp; lưu lại)
                        </label>
                        <div className="flex flex-col sm:flex-row gap-2">
                          <input
                            value={styleFeedback}
                            onChange={(e) => setStyleFeedback(e.target.value)}
                            placeholder="VD: Mở đầu gắt hơn trong 2 giây, nhiều con số thực tế, bỏ lời chào thừa, kết 2 phe tranh luận..."
                            className="flex-1 rounded-lg bg-[#0B1018] border border-slate-700 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
                          />
                          <button
                            type="button"
                            disabled={styleFeedback.trim().length < 3 || isRefiningStyle}
                            onClick={handleRefineStyleWithAI}
                            className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg bg-cyan-400 hover:brightness-110 disabled:opacity-45 text-[#0B1018] font-bold text-xs transition shrink-0"
                          >
                            <Wand2 className={`w-3.5 h-3.5 ${isRefiningStyle ? "animate-spin" : ""}`} />
                            {isRefiningStyle ? "AI đang học lại..." : "AI hiểu & cập nhật"}
                          </button>
                        </div>
                      </div>

                      {/* Manual Precision Editing Fields */}
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        <div>
                          <label className="block text-[11px] text-slate-400 mb-1">Tên phong cách</label>
                          <input
                            value={editingStyle.name}
                            onChange={(e) => setEditingStyle({ ...editingStyle, name: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] text-slate-400 mb-1">Tên kênh gắn cố định (để trống = không gắn)</label>
                          <input
                            value={editingStyle.brand_name}
                            onChange={(e) => setEditingStyle({ ...editingStyle, brand_name: e.target.value })}
                            placeholder="VD: Hồ Sơ Vĩ Mô (hoặc để trống)"
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                        <div className="sm:col-span-2">
                          <label className="block text-[11px] text-slate-400 mb-1">Tóm tắt phong cách</label>
                          <textarea
                            rows={2}
                            value={editingStyle.summary}
                            onChange={(e) => setEditingStyle({ ...editingStyle, summary: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] text-slate-400 mb-1">Cách mở Hook 3s đầu</label>
                          <input
                            value={editingStyle.hook_style}
                            onChange={(e) => setEditingStyle({ ...editingStyle, hook_style: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] text-slate-400 mb-1">Nhịp cắt &amp; cấu trúc</label>
                          <input
                            value={editingStyle.pacing}
                            onChange={(e) => setEditingStyle({ ...editingStyle, pacing: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                        <div className="sm:col-span-2">
                          <label className="block text-[11px] text-slate-400 mb-1">Giọng điệu kể chuyện</label>
                          <input
                            value={editingStyle.tone}
                            onChange={(e) => setEditingStyle({ ...editingStyle, tone: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                        <div className="sm:col-span-2">
                          <label className="block text-[11px] text-[#F5A623] font-semibold mb-1">
                            Quy tắc / Yêu cầu riêng bắt buộc cho AI (AI đọc lại ở mọi tập mới)
                          </label>
                          <textarea
                            rows={2}
                            value={editingStyle.custom_instructions}
                            onChange={(e) => setEditingStyle({ ...editingStyle, custom_instructions: e.target.value })}
                            placeholder="VD: Luôn dùng câu ngắn dưới 15 từ, nhấn mạnh số liệu có đơn vị rõ ràng, không dùng từ sáo rỗng, cảnh cuối đặt câu hỏi 2 phe..."
                            className="w-full rounded-lg bg-[#101826] border border-[#F5A623]/40 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                      </div>

                      {/* Synced Voice / Frame / FPS Defaults (no fixed color theme or B-roll keywords!) */}
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-1">Giọng mặc định</label>
                          <select
                            value={editingStyle.voice_key}
                            onChange={(e) => setEditingStyle({ ...editingStyle, voice_key: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2 py-1.5 text-xs text-white"
                          >
                            {voices.map((v) => (
                              <option key={v.id} value={v.id}>{v.label}</option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-1">Khung TikTok mặc định</label>
                          <select
                            value={editingStyle.frame_style}
                            onChange={(e) => setEditingStyle({ ...editingStyle, frame_style: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2 py-1.5 text-xs text-white"
                          >
                            {frameStyles.map((fs) => (
                              <option key={fs.id} value={fs.id}>{fs.label}</option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-1">Độ mượt khung hình</label>
                          <select
                            value={editingStyle.default_fps || 60}
                            onChange={(e) => setEditingStyle({ ...editingStyle, default_fps: Number(e.target.value) })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2 py-1.5 text-xs text-white"
                          >
                            {fpsOptions.map((opt) => (
                              <option key={opt.value} value={opt.value}>{opt.label}</option>
                            ))}
                          </select>
                        </div>
                        <div>
                          <label className="block text-[10px] text-slate-400 mb-1">Bản đồ cảnh 1</label>
                          <select
                            value={editingStyle.location_preset}
                            onChange={(e) => setEditingStyle({ ...editingStyle, location_preset: e.target.value })}
                            className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2 py-1.5 text-xs text-white"
                          >
                            {(meta?.locations || []).map((loc) => (
                              <option key={loc.id} value={loc.id}>{loc.label}</option>
                            ))}
                          </select>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                        <label className="inline-flex items-center gap-1.5 text-xs text-slate-300 cursor-pointer select-none">
                          <input
                            type="checkbox"
                            checked={editingStyle.is_default}
                            onChange={(e) => setEditingStyle({ ...editingStyle, is_default: e.target.checked })}
                            className="accent-[#F5A623]"
                          />
                          Tự động áp dụng phong cách này mỗi khi mở trang
                        </label>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => setEditingStyle(null)}
                            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-700 text-xs text-slate-300 hover:text-white"
                          >
                            <X className="w-3.5 h-3.5" />
                            Hủy
                          </button>
                          <button
                            type="button"
                            disabled={isSavingStyle || !editingStyle.name.trim()}
                            onClick={handleSaveEditedStyle}
                            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-[#F5A623] hover:brightness-110 disabled:opacity-50 text-[#0B1018] font-bold text-xs"
                          >
                            <Save className="w-3.5 h-3.5" />
                            {isSavingStyle ? "Đang lưu..." : "Lưu & Đồng bộ"}
                          </button>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* PER-STYLE VIRAL RESEARCH IDEA BANK (Managed inside the pinned style, 100% deduped!) */}
                  {showIdeaBank && (
                    <div className="pt-3 border-t border-slate-800/90 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-bold text-white">
                            <Flame className="w-3.5 h-3.5 text-[#F5A623]" />
                            Gợi ý nội dung viral theo phong cách này
                          </span>
                          <div className="inline-flex rounded-lg border border-slate-800 bg-[#101826] p-0.5 text-[11px]">
                            <button
                              type="button"
                              onClick={() => setIdeaTab("fresh")}
                              className={`px-2 py-0.5 rounded-md font-semibold transition ${
                                ideaTab === "fresh" ? "bg-[#F5A623] text-[#0B1018]" : "text-slate-400 hover:text-white"
                              }`}
                            >
                              Chưa làm ({freshIdeas.length})
                            </button>
                            <button
                              type="button"
                              onClick={() => setIdeaTab("used")}
                              className={`px-2 py-0.5 rounded-md font-semibold transition ${
                                ideaTab === "used" ? "bg-emerald-400 text-[#0B1018]" : "text-slate-400 hover:text-white"
                              }`}
                            >
                              Đã làm ({usedIdeas.length})
                            </button>
                          </div>
                          {dismissedCount > 0 && (
                            <span className="text-[10px] text-slate-500">Đã chặn lặp: {dismissedCount}</span>
                          )}
                        </div>
                      </div>

                      {/* Research & Generate Bar */}
                      <div className="flex flex-col sm:flex-row gap-2">
                        <input
                          value={ideaFocus}
                          onChange={(e) => setIdeaFocus(e.target.value)}
                          placeholder="Góc / lĩnh vực muốn đào sâu (để trống = AI tự nghiên cứu đa ngành hot nhất, tự loại mọi tập đã làm)..."
                          className="flex-1 rounded-lg bg-[#101826] border border-slate-700/80 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-[#F5A623] focus:outline-none"
                        />
                        <button
                          type="button"
                          disabled={isGeneratingIdeas}
                          onClick={handleGenerateIdeas}
                          className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-lg bg-gradient-to-r from-[#F5A623] to-[#f59e0b] hover:brightness-110 disabled:opacity-50 text-[#0B1018] font-bold text-xs transition shrink-0"
                        >
                          <Sparkles className={`w-3.5 h-3.5 ${isGeneratingIdeas ? "animate-spin" : ""}`} />
                          {isGeneratingIdeas ? "AI đang nghiên cứu số liệu & lọc trùng..." : "AI nghiên cứu & đề xuất 5 ý mới"}
                        </button>
                      </div>

                      {/* Fresh Ideas List */}
                      {ideaTab === "fresh" ? (
                        freshIdeas.length === 0 ? (
                          <div className="rounded-xl border border-dashed border-slate-700/80 bg-[#101826]/60 p-4 text-center text-xs text-slate-400">
                            Chưa có ý tưởng mới nào trong kho của phong cách <strong className="text-slate-200">{activeStyle.name}</strong>. Bấm{" "}
                            <strong className="text-[#F5A623]">AI nghiên cứu &amp; đề xuất 5 ý mới</strong> để AI tự tổng hợp kiến thức đa lĩnh vực, có số liệu thực tế và tự loại mọi bài đã làm.
                          </div>
                        ) : (
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                            {freshIdeas.map((idea) => {
                              const isSelected = activeIdeaId === idea.id;
                              return (
                                <div
                                  key={idea.id}
                                  className={`rounded-xl border p-3.5 flex flex-col justify-between gap-2.5 transition ${
                                    isSelected
                                      ? "border-emerald-400 bg-emerald-500/8"
                                      : "border-slate-800 bg-[#101826] hover:border-slate-700"
                                  }`}
                                >
                                  <div className="space-y-2">
                                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                                      <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-cyan-500/12 text-cyan-300 border border-cyan-500/25">
                                        <BookOpen className="w-3 h-3" />
                                        {idea.domain}
                                      </span>
                                      <div className="flex items-center gap-1.5">
                                        {idea.grounded && (
                                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                                            Số liệu live
                                          </span>
                                        )}
                                        <span className="inline-flex items-center gap-0.5 text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#F5A623]/15 text-[#F5A623] border border-[#F5A623]/30">
                                          <Flame className="w-2.5 h-2.5" />
                                          Viral {idea.viral_score}
                                        </span>
                                      </div>
                                    </div>

                                    <div className="text-xs font-bold text-white leading-snug">{idea.title}</div>

                                    <div className="text-[11px] text-amber-200/95 bg-[#0B1018] rounded-lg px-2.5 py-1.5 border border-slate-800/90 italic">
                                      “{idea.viral_hook}”
                                    </div>

                                    {idea.key_data && idea.key_data.length > 0 && (
                                      <ul className="space-y-1 text-[11px] text-slate-300">
                                        {idea.key_data.slice(0, 3).map((d, di) => (
                                          <li key={di} className="flex items-start gap-1.5 leading-snug">
                                            <span className="text-[#22D3EE] font-bold mt-0.5">•</span>
                                            <span>{d}</span>
                                          </li>
                                        ))}
                                      </ul>
                                    )}

                                    <div className="text-[10px] text-slate-400 space-y-0.5">
                                      {idea.sources && idea.sources.length > 0 && (
                                        <div><strong className="text-slate-300">Nguồn:</strong> {idea.sources.join(" · ")}</div>
                                      )}
                                      {idea.viral_reason && (
                                        <div><strong className="text-slate-300">Tiềm năng xu hướng:</strong> {idea.viral_reason}</div>
                                      )}
                                    </div>
                                  </div>

                                  <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-800/80">
                                    <button
                                      type="button"
                                      onClick={() => handleUseIdea(idea)}
                                      className={`flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                                        isSelected
                                          ? "bg-emerald-400 text-[#0B1018]"
                                          : "bg-cyan-400/15 hover:bg-cyan-400/25 border border-cyan-400/40 text-cyan-200"
                                      }`}
                                    >
                                      <ArrowUpRight className="w-3.5 h-3.5" />
                                      {isSelected ? "Đã nạp vào Prompt" : "Dùng viết kịch bản"}
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => handleUpdateIdeaStatus(idea, "dismissed")}
                                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-800 text-[11px] text-slate-400 hover:text-red-300 hover:border-red-500/35 transition"
                                      title="Ẩn ý tưởng này & không bao giờ gợi ý trùng lại"
                                    >
                                      <Ban className="w-3 h-3" />
                                      Bỏ qua
                                    </button>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )
                      ) : usedIdeas.length === 0 ? (
                        <div className="rounded-xl border border-slate-800 bg-[#101826]/60 p-3 text-center text-xs text-slate-400">
                          Chưa có ý tưởng nào đã dùng trong phong cách này. Các ý tưởng sau khi tạo kịch bản sẽ tự động chuyển vào đây và không bao giờ bị đề xuất lại.
                        </div>
                      ) : (
                        <div className="space-y-2">
                          {usedIdeas.map((idea) => (
                            <div
                              key={idea.id}
                              className="rounded-xl border border-slate-800 bg-[#101826] px-3 py-2.5 flex flex-wrap items-center justify-between gap-2"
                            >
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center gap-2">
                                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 font-semibold">
                                    Đã làm
                                  </span>
                                  <span className="text-[10px] text-cyan-300">{idea.domain}</span>
                                </div>
                                <div className="text-xs font-semibold text-slate-200 truncate mt-0.5">{idea.title}</div>
                              </div>
                              {idea.episode_id && (
                                <button
                                  type="button"
                                  onClick={() => openEpisode(idea.episode_id!)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold text-cyan-300 border border-slate-700"
                                >
                                  Mở dự án
                                </button>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {!activeStyle && refAnalysis && (
                <div className="rounded-xl bg-cyan-500/8 border border-cyan-500/30 p-3 text-xs text-slate-200 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-cyan-300">
                      Đã học phong cách {refAnalysis.author ? `từ ${refAnalysis.author}` : `(${refAnalysis.platform.toUpperCase()})`}
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        setRefAnalysis(null);
                        setReferenceUrl("");
                      }}
                      className="text-slate-400 hover:text-white text-[11px]"
                    >
                      Bỏ link
                    </button>
                  </div>
                  <p className="text-slate-300 leading-relaxed">{refAnalysis.style_dna.summary}</p>
                </div>
              )}
            </div>

            {/* 2. Prompt / Topic (Clean — no fixed keyword chips) */}
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <label className="block text-xs font-semibold uppercase tracking-wider text-slate-300">
                  2. Prompt / Ý tưởng &amp; số liệu của bạn
                </label>
                {activeIdeaId && activeIdeaTitle && (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-500/12 border border-emerald-500/35 text-[11px] text-emerald-300 font-medium">
                    <Check className="w-3 h-3" />
                    <span className="max-w-[260px] truncate">Đang dùng ý từ kho: {activeIdeaTitle}</span>
                    <button
                      type="button"
                      onClick={() => {
                        setActiveIdeaId(null);
                        setActiveIdeaTitle("");
                      }}
                      className="text-emerald-200/70 hover:text-white ml-0.5"
                      title="Bỏ liên kết ý tưởng"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </span>
                )}
              </div>
              <textarea
                ref={promptBoxRef}
                rows={4}
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                placeholder="Chọn 1 ý tưởng viral từ kho phong cách ở trên hoặc tự nhập chủ đề, số liệu của bạn... AI tự chọn hình ảnh B-roll và phối màu phù hợp."
                className="w-full rounded-xl bg-[#0B1018] border border-slate-700/80 px-4 py-3 text-sm text-white placeholder-slate-500 focus:border-[#F5A623] focus:outline-none leading-relaxed"
              />
            </div>

            {/* 3. Voice (2 Northern VN Voices) + TikTok Frame + Color Theme */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 pt-1">
              {/* Voices */}
              <div className="lg:col-span-5">
                <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300 mb-2">
                  <Mic className="w-3.5 h-3.5 text-[#F5A623]" />
                  Giọng đọc Miền Bắc (chuẩn Hà Nội)
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {voices.map((v) => {
                    const selected = voiceKey === v.id;
                    const isPlaying = playingVoice === v.id;
                    return (
                      <div
                        key={v.id}
                        onClick={() => setVoiceKey(v.id)}
                        className={`cursor-pointer rounded-xl border p-2.5 transition flex flex-col justify-between gap-2 ${
                          selected
                            ? "border-[#F5A623] bg-[#F5A623]/12 text-white"
                            : "border-slate-800 bg-[#0B1018] text-slate-300 hover:border-slate-700"
                        }`}
                      >
                        <div>
                          <div className="text-xs font-bold leading-snug">{v.label}</div>
                          <div className="text-[11px] text-slate-400 mt-0.5">{v.desc}</div>
                        </div>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleVoicePreview(v.id, v.preview_url);
                          }}
                          className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-1 rounded-lg w-fit transition ${
                            isPlaying
                              ? "bg-[#F5A623] text-[#0B1018]"
                              : "bg-slate-800 hover:bg-slate-700 text-slate-200"
                          }`}
                        >
                          {isPlaying ? <Square className="w-3 h-3" /> : <Volume2 className="w-3 h-3" />}
                          {isPlaying ? "Dừng" : "Nghe thử"}
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* TikTok Frame */}
              <div className="lg:col-span-4">
                <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300 mb-2">
                  <Smartphone className="w-3.5 h-3.5 text-[#22D3EE]" />
                  Khung hiển thị TikTok
                </label>
                <div className="grid grid-cols-2 gap-2">
                  {frameStyles.map((fs) => {
                    const selected = frameStyle === fs.id;
                    return (
                      <button
                        key={fs.id}
                        type="button"
                        onClick={() => setFrameStyle(fs.id)}
                        className={`text-left rounded-xl border p-2.5 transition ${
                          selected
                            ? "border-[#22D3EE] bg-cyan-500/12 text-white"
                            : "border-slate-800 bg-[#0B1018] text-slate-300 hover:border-slate-700"
                        }`}
                      >
                        <div className="text-xs font-bold">{fs.label}</div>
                        <div className="text-[11px] text-slate-400 mt-0.5 leading-snug">{fs.desc}</div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Frame Rate / Smoothness (30 / 60 / 120 FPS) */}
              <div className="lg:col-span-3">
                <label className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-300 mb-2">
                  <Gauge className="w-3.5 h-3.5 text-emerald-400" />
                  Độ mượt khung hình
                </label>
                <div className="flex flex-col gap-1.5">
                  {fpsOptions.map((opt) => {
                    const selected = fps === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setFps(opt.value)}
                        className={`flex items-center justify-between gap-2 rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                          selected
                            ? "border-emerald-400 bg-emerald-500/12 text-white"
                            : "border-slate-800 bg-[#0B1018] text-slate-400 hover:text-white"
                        }`}
                      >
                        <span>{opt.label}</span>
                        {opt.value >= 60 && (
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300">
                            {opt.value === 120 ? "MAX" : "HD"}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {/* Optional Advanced Drawer (Minimal: Brand & Opening Map only) */}
            <details className="rounded-xl border border-slate-800/80 bg-[#0B1018]/70 px-4 py-2.5">
              <summary className="cursor-pointer flex items-center gap-2 text-xs font-medium text-slate-400 hover:text-slate-200 select-none">
                <SlidersHorizontal className="w-3.5 h-3.5" />
                Tùy chọn thêm (Tên kênh, Địa điểm bản đồ mở đầu) — không cần chỉnh cũng chạy đẹp
              </summary>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mt-3 pt-3 border-t border-slate-800/70">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Tên kênh (để trống = không gắn)</label>
                  <input
                    value={brandName}
                    onChange={(e) => setBrandName(e.target.value)}
                    placeholder="VD: Kênh của bạn"
                    className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-2 text-xs text-white"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Bản đồ vệ tinh cảnh 1</label>
                  <select
                    value={locationPreset}
                    onChange={(e) => setLocationPreset(e.target.value)}
                    className="w-full rounded-lg bg-[#101826] border border-slate-700 px-2.5 py-2 text-xs text-white"
                  >
                    {(meta?.locations || []).map((loc) => (
                      <option key={loc.id} value={loc.id}>
                        {loc.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </details>

            {/* Primary CTA */}
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-xs text-slate-400">
                {activeStyle ? (
                  <span>
                    Đang áp dụng phong cách đã ghim:{" "}
                    <strong className="text-[#F5A623]">{activeStyle.name}</strong> — đồng bộ giọng, khung, {fps} FPS &amp; DNA kể chuyện (AI tự phối màu &amp; chọn B-roll).
                  </span>
                ) : (
                  `AI tự phối màu, chọn B-roll theo chủ đề, viết 9 cảnh kèm ảnh bìa 9:16 và sẵn sàng xuất ${fps} FPS.`
                )}
              </div>
              <button
                type="submit"
                disabled={isGenerating}
                className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-[#F5A623] to-[#f59e0b] hover:brightness-110 disabled:opacity-55 text-[#0B1018] font-extrabold text-sm shadow-lg shadow-[#F5A623]/20 transition w-full sm:w-auto"
              >
                <Sparkles className={`w-4 h-4 ${isGenerating ? "animate-spin" : ""}`} />
                {isGenerating ? "AI đang viết kịch bản & dựng ảnh bìa..." : "Tạo Kịch Bản & Ảnh Bìa"}
              </button>
            </div>
          </form>
        </section>

        {/* STEP 2 & 3: REVIEW SCRIPT + TIKTOK PREVIEW + RENDER */}
        {activeEp && (
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* LEFT: Compact Editable 9-Scene Script */}
            <div className="lg:col-span-7 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 bg-[#101826] border border-slate-800 rounded-2xl p-4">
                <div>
                  <div className="text-xs text-slate-400">Kịch bản đang mở · {activeEp.scenes.length} cảnh · ~{totalWords} từ (~{Math.round(totalWords / 3.9)}s)</div>
                  <input
                    value={activeEp.title}
                    onChange={(e) => setActiveEp({ ...activeEp, title: e.target.value })}
                    className="mt-0.5 bg-transparent font-bold text-base text-white focus:outline-none border-b border-transparent focus:border-[#F5A623] w-full"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => saveActiveEpisode()}
                  disabled={isSaving}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 border border-slate-700"
                >
                  <Save className="w-3.5 h-3.5" />
                  {isSaving ? "Đang lưu..." : "Lưu sửa"}
                </button>
              </div>

              {/* Cover Text Quick Edit */}
              <div className="rounded-2xl border border-slate-800 bg-[#101826] p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#F5A623]">Chữ trên Ảnh bìa</span>
                  <button
                    type="button"
                    onClick={() => handleRefreshThumb()}
                    disabled={isUpdatingThumb}
                    className="inline-flex items-center gap-1 text-xs text-cyan-300 hover:text-cyan-200 font-semibold"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${isUpdatingThumb ? "animate-spin" : ""}`} />
                    Cập nhật ảnh bìa
                  </button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <input
                    value={activeEp.cover?.line1 || ""}
                    onChange={(e) => updateCover({ line1: e.target.value })}
                    placeholder="Dòng chính nổi bật"
                    className="rounded-lg bg-[#0B1018] border border-slate-800 px-3 py-2 text-xs text-white"
                  />
                  <input
                    value={activeEp.cover?.line2 || ""}
                    onChange={(e) => updateCover({ line2: e.target.value })}
                    placeholder="Dòng phụ số liệu"
                    className="rounded-lg bg-[#0B1018] border border-slate-800 px-3 py-2 text-xs text-white"
                  />
                  <input
                    value={activeEp.cover?.red_bar || ""}
                    onChange={(e) => updateCover({ red_bar: e.target.value })}
                    placeholder="Thanh đỏ câu hỏi hút click"
                    className="rounded-lg bg-[#0B1018] border border-slate-800 px-3 py-2 text-xs text-white sm:col-span-2"
                  />
                </div>
              </div>

              {/* 9 Compact Accordion Scenes */}
              <div className="space-y-2">
                {activeEp.scenes.map((sc, idx) => {
                  const isOpen = openSceneIdx === idx;
                  return (
                    <div key={idx} className="rounded-xl border border-slate-800 bg-[#101826] overflow-hidden">
                      <button
                        type="button"
                        onClick={() => setOpenSceneIdx(isOpen ? null : idx)}
                        className="w-full px-4 py-3 flex items-center justify-between gap-3 text-left hover:bg-slate-800/40 transition"
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-slate-800 text-[#F5A623]">
                              Cảnh {idx + 1}
                            </span>
                            <span className="text-xs font-bold text-white truncate">
                              {sc.headline1} {sc.headline2 ? `· ${sc.headline2}` : ""}
                            </span>
                          </div>
                          <p className="text-xs text-slate-400 truncate mt-1">{sc.narration}</p>
                        </div>
                        {isOpen ? (
                          <ChevronUp className="w-4 h-4 text-slate-400 shrink-0" />
                        ) : (
                          <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
                        )}
                      </button>

                      {isOpen && (
                        <div className="px-4 pb-4 pt-1 border-t border-slate-800/80 space-y-2.5">
                          <div>
                            <label className="block text-[11px] text-slate-400 mb-1">Lời đọc Voiceover (sửa tự do)</label>
                            <textarea
                              rows={3}
                              value={sc.narration}
                              onChange={(e) => updateScene(idx, { narration: e.target.value })}
                              className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-3 py-2 text-xs text-white leading-relaxed"
                            />
                          </div>
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                            <div>
                              <label className="block text-[11px] text-slate-400 mb-1">Tiêu đề 1</label>
                              <input
                                value={sc.headline1}
                                onChange={(e) => updateScene(idx, { headline1: e.target.value })}
                                className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                              />
                            </div>
                            <div>
                              <label className="block text-[11px] text-slate-400 mb-1">Tiêu đề 2</label>
                              <input
                                value={sc.headline2}
                                onChange={(e) => updateScene(idx, { headline2: e.target.value })}
                                className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                              />
                            </div>
                            <div>
                              <label className="block text-[11px] text-slate-400 mb-1">Con số nổi bật</label>
                              <input
                                value={sc.hero_stat}
                                onChange={(e) => updateScene(idx, { hero_stat: e.target.value })}
                                className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2.5 py-1.5 text-xs text-[#F5A623] font-semibold"
                              />
                            </div>
                          </div>
                          <div className="grid grid-cols-2 gap-2">
                            <div>
                              <label className="block text-[11px] text-slate-400 mb-1">Bố cục cảnh</label>
                              <select
                                value={sc.template}
                                onChange={(e) => updateScene(idx, { template: e.target.value })}
                                className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2.5 py-1.5 text-xs text-white"
                              >
                                {(meta?.templates || []).map((t) => (
                                  <option key={t.id} value={t.id}>{t.label}</option>
                                ))}
                              </select>
                            </div>
                            <div>
                              <label className="block text-[11px] text-slate-400 mb-1">Hình ảnh / B-roll khớp cảnh (EN)</label>
                              <input
                                value={sc.visual_query || ""}
                                onChange={(e) => updateScene(idx, { visual_query: e.target.value })}
                                placeholder="vd: office worker coffee night"
                                className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2.5 py-1.5 text-xs text-cyan-200"
                              />
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* RIGHT: Sticky TikTok 9:16 Preview + Quick Export */}
            <div className="lg:col-span-5 lg:sticky lg:top-20 space-y-4">
              <div className="rounded-2xl border border-slate-800 bg-[#101826] p-4 space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                    {activeEp.video_url ? "Video MP4 Hoàn Chỉnh" : "Xem trước 9:16"}
                  </span>
                  <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-300 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={showTikTokOverlay}
                      onChange={(e) => setShowTikTokOverlay(e.target.checked)}
                      className="accent-[#22D3EE]"
                    />
                    Khung an toàn TikTok
                  </label>
                </div>

                {/* 9:16 Preview Stage with realistic TikTok Safe-Zone Overlay */}
                <div className="relative mx-auto max-w-[290px] aspect-[9/16] rounded-2xl overflow-hidden bg-[#060911] border border-slate-700 shadow-2xl">
                  {activeEp.video_url ? (
                    <video
                      key={activeEp.video_url}
                      src={`${API_BASE_URL}${activeEp.video_url}`}
                      poster={activeEp.thumb_url ? `${API_BASE_URL}${activeEp.thumb_url}` : undefined}
                      controls
                      playsInline
                      className="w-full h-full object-cover"
                    />
                  ) : activeEp.thumb_url ? (
                    <img
                      key={`${activeEp.thumb_url}_${thumbRetry}`}
                      src={`${API_BASE_URL}${activeEp.thumb_url}${activeEp.thumb_url.includes("?") ? "&" : "?"}r=${thumbRetry}`}
                      alt="Ảnh bìa 9:16"
                      onError={() => {
                        if (thumbRetry < 3) {
                          setTimeout(() => setThumbRetry((n) => n + 1), 1500);
                        }
                      }}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <div className="w-full h-full flex items-center justify-center text-xs text-slate-500">
                      Chưa có ảnh bìa
                    </div>
                  )}

                  {/* TikTok UI Safe-Zone Guide (pointer-events-none so video controls still work!) */}
                  {showTikTokOverlay && (
                    <div className="pointer-events-none absolute inset-0">
                      {/* Top TikTok tabs zone */}
                      <div className="absolute top-2 inset-x-0 flex justify-center gap-3 text-[9px] font-semibold text-white/45 tracking-wide">
                        <span>Đang Follow</span>
                        <span className="text-white/75 border-b border-white/70 pb-0.5">Dành cho bạn</span>
                      </div>
                      {/* Right TikTok action buttons safe zone */}
                      <div className="absolute right-2 bottom-20 flex flex-col items-center gap-3 text-white/45">
                        <div className="w-7 h-7 rounded-full border border-white/40 bg-black/30" />
                        <div className="w-6 h-6 rounded-full bg-black/35 border border-white/30 flex items-center justify-center text-[9px]">♥</div>
                        <div className="w-6 h-6 rounded-full bg-black/35 border border-white/30 flex items-center justify-center text-[9px]">💬</div>
                        <div className="w-6 h-6 rounded-full bg-black/35 border border-white/30 flex items-center justify-center text-[9px]">★</div>
                        <div className="w-6 h-6 rounded-full bg-black/35 border border-white/30 flex items-center justify-center text-[9px]">↗</div>
                      </div>
                      {/* Bottom caption zone */}
                      <div className="absolute left-3 right-12 bottom-4 space-y-1">
                        <div className="h-2 w-24 rounded bg-white/30" />
                        <div className="h-1.5 w-36 rounded bg-white/20" />
                      </div>
                    </div>
                  )}
                </div>

                {/* Per-video Edit Direction (AI Director) */}
                <div>
                  <label className="block text-[10px] text-slate-400 mb-1">Phong cách dựng riêng cho video này (không phụ đề)</label>
                  <select
                    value={activeEp.edit_style || "cinematic_broll"}
                    onChange={(e) => {
                      const updated = { ...activeEp, edit_style: e.target.value };
                      setActiveEp(updated);
                      handleRefreshThumb(updated);
                    }}
                    className="w-full rounded-lg bg-[#0B1018] border border-cyan-500/40 px-2.5 py-1.5 text-xs text-cyan-200 font-medium"
                  >
                    {editStyles.map((es) => (
                      <option key={es.id} value={es.id}>{es.label}</option>
                    ))}
                  </select>
                </div>

                {/* Quick Voice / Theme / Frame Switch right before Render */}
                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="block text-[10px] text-slate-400 mb-1">Giọng đọc</label>
                    <select
                      value={activeEp.voice_key || "north_male"}
                      onChange={(e) => setActiveEp({ ...activeEp, voice_key: e.target.value })}
                      className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2 py-1.5 text-[11px] text-white"
                    >
                      {voices.map((v) => (
                        <option key={v.id} value={v.id}>{v.id === "north_male" ? "Nam Bắc" : "Nữ Bắc"}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10px] text-slate-400 mb-1">Khung TikTok</label>
                    <select
                      value={activeEp.frame_style || "tiktok_frame"}
                      onChange={(e) => {
                        const updated = { ...activeEp, frame_style: e.target.value };
                        setActiveEp(updated);
                        handleRefreshThumb(updated);
                      }}
                      className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2 py-1.5 text-[11px] text-white"
                    >
                      <option value="tiktok_frame">Khung TikTok</option>
                      <option value="minimal_clean">Tối giản</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10px] text-slate-400 mb-1">Độ mượt (FPS)</label>
                    <select
                      value={fps}
                      onChange={(e) => {
                        const nextFps = Number(e.target.value);
                        setFps(nextFps);
                        setActiveEp({ ...activeEp, fps: nextFps });
                      }}
                      className="w-full rounded-lg bg-[#0B1018] border border-slate-700 px-2 py-1.5 text-[11px] text-emerald-300 font-semibold"
                    >
                      <option value={30}>30 FPS</option>
                      <option value={60}>60 FPS (Mượt)</option>
                      <option value={120}>120 FPS (Siêu mượt)</option>
                    </select>
                  </div>
                </div>

                {/* Render Progress */}
                {activeEp.status === "RENDERING" && (
                  <div className="rounded-xl bg-[#0B1018] border border-[#F5A623]/40 p-3 space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-[#F5A623] font-semibold flex items-center gap-1.5">
                        <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                        Đang dựng video...
                      </span>
                      <span className="font-mono text-white font-bold">{activeEp.progress}%</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-gradient-to-r from-[#F5A623] to-[#22D3EE] transition-all duration-500"
                        style={{ width: `${Math.max(4, activeEp.progress)}%` }}
                      />
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-[11px] text-slate-400">{activeEp.step_message}</div>
                      <button
                        type="button"
                        onClick={() => handleStartRender(true)}
                        className="text-[11px] text-amber-300 hover:underline shrink-0"
                      >
                        Chạy lại
                      </button>
                    </div>
                  </div>
                )}

                {activeEp.status === "FAILED" && activeEp.error && (
                  <div className="rounded-xl bg-red-500/10 border border-red-500/40 p-3 text-xs text-red-200">
                    Lỗi dựng video: {activeEp.error}
                  </div>
                )}

                {/* Export Button */}
                <button
                  type="button"
                  disabled={activeEp.status === "RENDERING" || isStartingRender}
                  onClick={() => handleStartRender(false)}
                  className="w-full inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-gradient-to-r from-[#22D3EE] to-[#06b6d4] hover:brightness-110 disabled:opacity-50 text-[#0B1018] font-extrabold text-sm shadow-lg shadow-cyan-500/20 transition"
                >
                  <Film className="w-4 h-4" />
                  {activeEp.status === "RENDERING" || isStartingRender
                    ? "Đang xuất Video MP4..."
                    : activeEp.video_url
                    ? `Xuất lại Video MP4 (${fps} FPS)`
                    : `Xuất Video MP4 (${fps} FPS)`}
                </button>

                {/* Download Buttons */}
                {(activeEp.video_url || activeEp.thumb_url) && (
                  <div className="grid grid-cols-2 gap-2">
                    {activeEp.video_url && (
                      <a
                        href={`${API_BASE_URL}${activeEp.video_url}`}
                        download
                        className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/40 text-emerald-300 text-xs font-bold transition"
                      >
                        <Download className="w-3.5 h-3.5" />
                        Tải Video MP4
                      </a>
                    )}
                    {activeEp.thumb_url && (
                      <a
                        href={`${API_BASE_URL}${activeEp.thumb_url}`}
                        download
                        className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-bold transition"
                      >
                        <Download className="w-3.5 h-3.5" />
                        Tải Ảnh Bìa
                      </a>
                    )}
                  </div>
                )}

                {/* 1-Click TikTok Caption & Pinned Comment */}
                <div className="space-y-2 pt-2 border-t border-slate-800">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold text-slate-400">Caption TikTok</span>
                    <button
                      type="button"
                      onClick={() => copyText("cap", activeEp.tiktok_caption || "")}
                      className="inline-flex items-center gap-1 text-[11px] text-[#F5A623] hover:underline"
                    >
                      {copiedKey === "cap" ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                      {copiedKey === "cap" ? "Đã copy" : "Copy"}
                    </button>
                  </div>
                  <p className="text-xs text-slate-300 bg-[#0B1018] rounded-lg p-2.5 border border-slate-800/80 whitespace-pre-wrap">
                    {activeEp.tiktok_caption}
                  </p>

                  <div className="flex items-center justify-between pt-1">
                    <span className="text-[11px] font-semibold text-slate-400">Bình luận ghim</span>
                    <button
                      type="button"
                      onClick={() => copyText("pin", activeEp.pinned_comment || "")}
                      className="inline-flex items-center gap-1 text-[11px] text-[#22D3EE] hover:underline"
                    >
                      {copiedKey === "pin" ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                      {copiedKey === "pin" ? "Đã copy" : "Copy"}
                    </button>
                  </div>
                  <p className="text-xs text-slate-300 bg-[#0B1018] rounded-lg p-2.5 border border-slate-800/80">
                    {activeEp.pinned_comment}
                  </p>
                </div>
              </div>
            </div>
          </section>
        )}

        {/* RECENT PROJECTS — SORTABLE & GROUPED BY STYLE */}
        {episodes.length > 0 && (
          <section className="rounded-2xl border border-slate-800 bg-[#101826] p-4 sm:p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-300">
                <FolderKanban className="w-4 h-4 text-[#F5A623]" />
                Dự án gần đây ({filteredEpisodes.length}/{episodes.length})
              </div>
              <div className="inline-flex rounded-xl border border-slate-800 bg-[#0B1018] p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setProjectGroupByStyle(true)}
                  className={`px-2.5 py-1 rounded-lg font-semibold transition ${
                    projectGroupByStyle ? "bg-[#F5A623] text-[#0B1018]" : "text-slate-400 hover:text-white"
                  }`}
                >
                  Nhóm theo phong cách
                </button>
                <button
                  type="button"
                  onClick={() => setProjectGroupByStyle(false)}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold transition ${
                    !projectGroupByStyle ? "bg-cyan-400 text-[#0B1018]" : "text-slate-400 hover:text-white"
                  }`}
                >
                  <Clock className="w-3 h-3" />
                  Mới nhất
                </button>
              </div>
            </div>

            {/* Quick Style Filter Pills */}
            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => setProjectStyleFilter("ALL")}
                className={`px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition ${
                  projectStyleFilter === "ALL"
                    ? "border-[#F5A623] bg-[#F5A623]/15 text-[#F5A623]"
                    : "border-slate-800 bg-[#0B1018] text-slate-400 hover:text-white"
                }`}
              >
                Tất cả ({episodes.length})
              </button>
              {styleFilterOptions.map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => setProjectStyleFilter(opt.key)}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg border text-[11px] font-semibold transition ${
                    projectStyleFilter === opt.key
                      ? "border-cyan-400 bg-cyan-500/15 text-cyan-200"
                      : "border-slate-800 bg-[#0B1018] text-slate-400 hover:text-white"
                  }`}
                >
                  {opt.key !== "__NONE__" && <Pin className="w-3 h-3 text-[#F5A623]" />}
                  <span className="max-w-[160px] truncate">{opt.label}</span>
                  <span className="text-[10px] opacity-75">({opt.count})</span>
                </button>
              ))}
            </div>

            {projectGroupByStyle ? (
              <div className="space-y-4">
                {groupedEpisodes.map((grp) => {
                  const matchedStyle = grp.styleId ? savedStyles.find((s) => s.id === grp.styleId) : null;
                  return (
                    <div key={grp.key} className="space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2 pb-1.5 border-b border-slate-800/80">
                        <div className="flex items-center gap-2">
                          <Pin className={`w-3.5 h-3.5 ${grp.key !== "__NONE__" ? "text-[#F5A623]" : "text-slate-500"}`} />
                          <span className="text-xs font-bold text-white">{grp.label}</span>
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                            {grp.items.length} video
                          </span>
                        </div>
                        {matchedStyle && (
                          <button
                            type="button"
                            onClick={() => {
                              applyStyleToForm(matchedStyle);
                              window.scrollTo({ top: 0, behavior: "smooth" });
                            }}
                            className="text-[11px] font-semibold text-cyan-300 hover:text-cyan-200"
                          >
                            + Tạo video mới theo phong cách này
                          </button>
                        )}
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                        {grp.items.map((ep) => (
                          <div
                            key={ep.id}
                            onClick={() => openEpisode(ep.id)}
                            className={`cursor-pointer rounded-xl border p-3 flex items-center gap-3 transition ${
                              activeEp?.id === ep.id
                                ? "border-[#F5A623] bg-[#F5A623]/10"
                                : "border-slate-800 bg-[#0B1018] hover:border-slate-700"
                            }`}
                          >
                            {ep.thumb_url ? (
                              <img
                                src={`${API_BASE_URL}${ep.thumb_url}`}
                                alt=""
                                className="w-11 h-16 rounded-lg object-cover border border-slate-700 shrink-0"
                              />
                            ) : (
                              <div className="w-11 h-16 rounded-lg bg-slate-800 shrink-0" />
                            )}
                            <div className="min-w-0 flex-1">
                              <div className="text-xs font-bold text-white truncate">{ep.title}</div>
                              <div className="flex flex-wrap items-center gap-1.5 mt-1 text-[11px] text-slate-400">
                                <span>{ep.voice_key === "north_female" ? "Nữ Bắc" : "Nam Bắc"}</span>
                                <span>·</span>
                                <span className="text-emerald-300">{ep.fps || 60} FPS</span>
                                <span>·</span>
                                <span
                                  className={
                                    ep.status === "COMPLETED"
                                      ? "text-emerald-400 font-semibold"
                                      : ep.status === "RENDERING"
                                      ? "text-[#F5A623] font-semibold"
                                      : "text-slate-400"
                                  }
                                >
                                  {ep.status === "COMPLETED" ? "Đã có MP4" : ep.status === "RENDERING" ? `${ep.progress}%` : "Bản nháp"}
                                </span>
                              </div>
                            </div>
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                handleDeleteEpisode(ep.id);
                              }}
                              className="p-1.5 rounded-lg text-slate-500 hover:text-red-400 hover:bg-red-500/10"
                              title="Xóa"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {filteredEpisodes.map((ep) => (
                  <div
                    key={ep.id}
                    onClick={() => openEpisode(ep.id)}
                    className={`cursor-pointer rounded-xl border p-3 flex items-center gap-3 transition ${
                      activeEp?.id === ep.id
                        ? "border-[#F5A623] bg-[#F5A623]/10"
                        : "border-slate-800 bg-[#0B1018] hover:border-slate-700"
                    }`}
                  >
                    {ep.thumb_url ? (
                      <img
                        src={`${API_BASE_URL}${ep.thumb_url}`}
                        alt=""
                        className="w-11 h-16 rounded-lg object-cover border border-slate-700 shrink-0"
                      />
                    ) : (
                      <div className="w-11 h-16 rounded-lg bg-slate-800 shrink-0" />
                    )}
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-bold text-white truncate">{ep.title}</div>
                      <div className="flex flex-wrap items-center gap-1.5 mt-1 text-[11px] text-slate-400">
                        {epStyleLabel(ep) && epStyleGroupKey(ep) !== "__NONE__" && (
                          <>
                            <span className="text-[#F5A623] truncate max-w-[110px]">{epStyleLabel(ep)}</span>
                            <span>·</span>
                          </>
                        )}
                        <span>{ep.voice_key === "north_female" ? "Nữ Bắc" : "Nam Bắc"}</span>
                        <span>·</span>
                        <span className="text-emerald-300">{ep.fps || 60} FPS</span>
                        <span>·</span>
                        <span
                          className={
                            ep.status === "COMPLETED"
                              ? "text-emerald-400 font-semibold"
                              : ep.status === "RENDERING"
                              ? "text-[#F5A623] font-semibold"
                              : "text-slate-400"
                          }
                        >
                          {ep.status === "COMPLETED" ? "Đã có MP4" : ep.status === "RENDERING" ? `${ep.progress}%` : "Bản nháp"}
                        </span>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteEpisode(ep.id);
                      }}
                      className="p-1.5 rounded-lg text-slate-500 hover:text-red-400 hover:bg-red-500/10"
                      title="Xóa"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}
      </main>
    </div>
  );
}
