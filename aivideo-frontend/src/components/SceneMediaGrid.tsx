"use client";

import React, { useEffect, useRef, useState } from "react";
import { SceneData, SlideDataSpec } from "@/lib/api";
import {
  Play,
  Pause,
  RefreshCw,
  Image as ImageIcon,
  Layers,
  Check,
} from "lucide-react";

const SPEAKER_BADGES: Record<string, { label: string; cls: string }> = {
  narrator: { label: "🎙️ Dẫn chuyện", cls: "bg-amber-950/70 text-amber-300 border-amber-700/50" },
  male_char: { label: "👦 Nhân vật Nam", cls: "bg-sky-950/70 text-sky-300 border-sky-700/50" },
  female_char: { label: "👧 Nhân vật Nữ", cls: "bg-rose-950/70 text-rose-300 border-rose-700/50" },
};

const MOTION_LABELS: Record<string, string> = {
  zoom_in: "🔍 Zoom cận cảnh",
  zoom_out: "🔭 Zoom mở rộng",
  pan_right: "➡️ Lia máy phải",
  pan_left: "⬅️ Lia máy trái",
  tilt_up: "⬆️ Nâng góc máy",
};

interface SceneMediaGridProps {
  scenes: SceneData[];
  videoStyle?: string;
  onRegenerateImage: (
    sceneId: string,
    customPrompt?: string,
    slidePatch?: SlideDataSpec
  ) => Promise<void>;
  regeneratingImageId: string | null;
  targetRatio: string;
}

const TEMPLATE_LABELS: Record<string, string> = {
  ai_3d_metaphor: "Vật thể 3D Ẩn dụ (AI Bespoke)",
  candlestick_chart: "Chart Nến OHLCV + MA20/200",
  press_clipping: "Thẻ Tư liệu Báo chí / BCTC",
  flow_pipeline: "Chuỗi Dòng chảy 3 bước",
  portfolio_treemap: "Bản đồ Tỷ trọng Danh mục",
  waterfall_bridge: "Biểu đồ Cầu Lợi nhuận",
  versus_split: "Đối đầu 2 cực (VS)",
  timeline_milestones: "Lộ trình Cột mốc",
  bar_comparison: "Biểu đồ Cột đối chiếu",
  radial_gauge: "Vòng đồng hồ Tỷ trọng",
  matrix_40: "Ma trận 40 Ô tỷ lệ",
  index_pedestal: "Bệ 3D Chỉ số & Nến",
  brand_outro: "Outro Thương hiệu",
};

export function SceneMediaGrid({
  scenes,
  videoStyle = "fintech",
  onRegenerateImage,
  regeneratingImageId,
  targetRatio,
}: SceneMediaGridProps) {
  const [playingAudioId, setPlayingAudioId] = useState<string | null>(null);
  const [slideEdits, setSlideEdits] = useState<Record<string, SlideDataSpec>>({});
  const [promptEdits, setPromptEdits] = useState<Record<string, string>>({});
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current = null;
      }
    };
  }, []);

  const stopCurrentAudio = () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    setPlayingAudioId(null);
  };

  const toggleAudio = (sceneId: string, audioUrl?: string) => {
    if (playingAudioId === sceneId) {
      stopCurrentAudio();
      return;
    }
    stopCurrentAudio();
    if (!audioUrl || audioUrl.includes("assets.example.com")) return;

    const audio = new Audio(audioUrl);
    audioRef.current = audio;
    setPlayingAudioId(sceneId);

    audio.onended = () => {
      if (audioRef.current === audio) audioRef.current = null;
      setPlayingAudioId(null);
    };
    audio.onerror = () => {
      if (audioRef.current === audio) audioRef.current = null;
      setPlayingAudioId(null);
    };
    audio.play().catch(() => {
      if (audioRef.current === audio) audioRef.current = null;
      setPlayingAudioId(null);
    });
  };

  const patchSlideField = (scene: SceneData, field: keyof SlideDataSpec, value: string) => {
    setSlideEdits((prev) => ({
      ...prev,
      [scene.id]: {
        ...(scene.slide_data || {}),
        ...(prev[scene.id] || {}),
        [field]: value,
      },
    }));
  };

  const totalDuration = scenes.reduce((acc, s) => acc + (s.duration_seconds || 0), 0);

  return (
    <div className="flex flex-col gap-5 p-5 bg-slate-900/50 border border-slate-800/80 rounded-2xl h-full overflow-y-auto">
      {/* Header */}
      <div className="border-b border-slate-800 pb-3 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Layers className="w-4 h-4 text-amber-400" />
            Storyboard Slide Đồ Họa ({scenes.length} Slides)
          </h2>
          <p className="text-xs text-slate-400">
            Xem trước toàn bộ slide Dark Navy 9:16, nghe thử giọng đọc & chỉnh nhanh số liệu trên từng slide
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-mono px-2.5 py-1 rounded bg-amber-950/60 text-amber-300 border border-amber-800/50">
            Tổng thời lượng: ~{Math.floor(totalDuration / 60)}p{Math.round(totalDuration % 60).toString().padStart(2, "0")}s
          </span>
          <span className="text-[11px] font-mono px-2 py-1 rounded bg-slate-800 text-slate-300">
            {targetRatio}
          </span>
        </div>
      </div>

      {scenes.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center text-center py-16 text-slate-400 gap-3">
          <ImageIcon className="w-10 h-10 text-slate-600" />
          <p className="text-sm font-semibold text-slate-300">
            Chưa có slide nào trong dự án này
          </p>
          <p className="text-xs text-slate-500 max-w-md">
            Anh chỉ cần nhập tên cổ phiếu / chủ đề (VD: FPT, VIC, VN-Index tuần này) vào ô phía trên rồi bấm &ldquo;⚡ Tạo &amp; Xuất Video Ngay&rdquo;!
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
          {scenes.map((scene) => {
            const isRegen = regeneratingImageId === scene.id;
            const isAudioPlaying = playingAudioId === scene.id;
            const spec: SlideDataSpec = {
              ...(scene.slide_data || {}),
              ...(slideEdits[scene.id] || {}),
            };
            const hasEditedSlide = !!slideEdits[scene.id];
            const isFintechCard = videoStyle === "fintech" && Boolean(spec.visual_template);
            const spkInfo = SPEAKER_BADGES[spec.speaker_role || "narrator"] || SPEAKER_BADGES.narrator;
            const currentPrompt = promptEdits[scene.id] ?? scene.visual_prompt;

            return (
              <div
                key={scene.id}
                className="bg-[#060A13] border border-slate-800/90 hover:border-amber-500/40 rounded-xl overflow-hidden flex flex-col transition-all"
              >
                {/* Top Strip */}
                <div className="px-3.5 py-2.5 bg-slate-900/90 border-b border-slate-800 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-bold text-xs text-amber-400">
                      Cảnh #{scene.scene_order.toString().padStart(2, "0")}
                    </span>
                    {spec.chapter_tag && (
                      <span className="text-[10px] font-bold tracking-wider px-2 py-0.5 rounded bg-slate-800 text-slate-200 uppercase">
                        {spec.chapter_tag}
                      </span>
                    )}
                    {!isFintechCard && (
                      <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${spkInfo.cls}`}>
                        {spec.speaker_name ? `${spkInfo.label.split(" ")[0]} ${spec.speaker_name}` : spkInfo.label}
                      </span>
                    )}
                  </div>
                  <span className="text-[10px] font-mono text-slate-400 shrink-0">
                    {isFintechCard
                      ? TEMPLATE_LABELS[spec.visual_template || "bar_comparison"] || spec.visual_template
                      : spec.has_motion_clip
                      ? "🎬 AI Motion Thật"
                      : MOTION_LABELS[spec.camera_motion || "zoom_in"] || "2.5D Cinema"}{" "}
                    • {scene.duration_seconds.toFixed(1)}s
                  </span>
                </div>

                {/* Full 9:16 Preview + Inline Quick-Edit Side-by-Side */}
                <div className="grid grid-cols-12 gap-3 p-3 items-start">
                  {/* Left: Uncropped 9:16 Preview */}
                  <div className="col-span-6 relative aspect-[9/16] bg-[#050810] rounded-lg border border-slate-800/80 overflow-hidden flex items-center justify-center">
                    {scene.image_url ? (
                      <img
                        src={scene.image_url}
                        alt={`Scene ${scene.scene_order}`}
                        className="w-full h-full object-contain"
                      />
                    ) : (
                      <div className="flex flex-col items-center text-slate-600 gap-1">
                        <ImageIcon className="w-6 h-6" />
                        <span className="text-[10px]">Đang vẽ cảnh...</span>
                      </div>
                    )}

                    {isRegen && (
                      <div className="absolute inset-0 bg-black/80 backdrop-blur-sm flex flex-col items-center justify-center gap-2 text-amber-400">
                        <RefreshCw className="w-6 h-6 animate-spin" />
                        <span className="text-[11px] font-semibold">Đang vẽ lại cảnh AI...</span>
                      </div>
                    )}
                  </div>

                  {/* Right: Mode-Specific Controls */}
                  <div className="col-span-6 flex flex-col gap-2">
                    {isFintechCard ? (
                      <>
                        <div>
                          <label className="text-[10px] text-slate-400 font-semibold">Tiêu đề dòng 1 (Trắng):</label>
                          <input
                            type="text"
                            value={spec.headline_line1 || ""}
                            onChange={(e) => patchSlideField(scene, "headline_line1", e.target.value)}
                            className="w-full mt-0.5 bg-slate-900 border border-slate-800 rounded px-2 py-1 text-[11px] font-bold text-white uppercase focus:outline-none focus:border-amber-500"
                          />
                        </div>

                        <div>
                          <label className="text-[10px] text-slate-400 font-semibold">Tiêu đề dòng 2 (Nhấn màu):</label>
                          <input
                            type="text"
                            value={spec.headline_line2 || ""}
                            onChange={(e) => patchSlideField(scene, "headline_line2", e.target.value)}
                            className="w-full mt-0.5 bg-slate-900 border border-slate-800 rounded px-2 py-1 text-[11px] font-bold text-amber-300 uppercase focus:outline-none focus:border-amber-500"
                          />
                        </div>

                        <div>
                          <label className="text-[10px] text-slate-400 font-semibold">Con số đinh (Bottom Metric):</label>
                          <input
                            type="text"
                            value={spec.bottom_metric || ""}
                            onChange={(e) => patchSlideField(scene, "bottom_metric", e.target.value)}
                            className="w-full mt-0.5 bg-slate-900 border border-slate-800 rounded px-2 py-1 text-[11px] font-extrabold text-emerald-300 focus:outline-none focus:border-amber-500"
                          />
                        </div>

                        <div>
                          <label className="text-[10px] text-slate-400 font-semibold">Mẫu đồ họa:</label>
                          <select
                            value={spec.visual_template || "bar_comparison"}
                            onChange={(e) => patchSlideField(scene, "visual_template", e.target.value)}
                            className="w-full mt-0.5 bg-slate-900 border border-slate-800 rounded px-2 py-1 text-[11px] text-slate-200 focus:outline-none focus:border-amber-500"
                          >
                            {Object.entries(TEMPLATE_LABELS).map(([k, lbl]) => (
                              <option key={k} value={k}>
                                {lbl}
                              </option>
                            ))}
                          </select>
                        </div>

                        <button
                          onClick={async () => {
                            await onRegenerateImage(scene.id, undefined, spec);
                            setSlideEdits((prev) => {
                              const copy = { ...prev };
                              delete copy[scene.id];
                              return copy;
                            });
                          }}
                          disabled={isRegen}
                          className={`mt-1 w-full py-1.5 rounded-lg text-[11px] font-bold flex items-center justify-center gap-1.5 transition-all ${
                            hasEditedSlide
                              ? "bg-amber-500 hover:bg-amber-400 text-slate-950 shadow-md shadow-amber-500/20"
                              : "bg-slate-800 hover:bg-slate-700 text-slate-200"
                          }`}
                        >
                          {isRegen ? (
                            <RefreshCw className="w-3 h-3 animate-spin" />
                          ) : hasEditedSlide ? (
                            <Check className="w-3 h-3" />
                          ) : (
                            <RefreshCw className="w-3 h-3" />
                          )}
                          <span>{hasEditedSlide ? "Lưu & Vẽ Lại Slide" : "Vẽ Lại Slide"}</span>
                        </button>
                      </>
                    ) : (
                      <>
                        <div>
                          <label className="text-[10px] text-slate-400 font-semibold">
                            Mô tả khung hình AI (Character DNA đã khóa):
                          </label>
                          <textarea
                            rows={6}
                            value={currentPrompt}
                            onChange={(e) =>
                              setPromptEdits((prev) => ({ ...prev, [scene.id]: e.target.value }))
                            }
                            className="w-full mt-1 bg-slate-900 border border-slate-800 rounded-lg p-2 text-[11px] text-slate-200 leading-relaxed focus:outline-none focus:border-amber-500"
                          />
                        </div>

                        <button
                          onClick={async () => {
                            await onRegenerateImage(scene.id, currentPrompt);
                            setPromptEdits((prev) => {
                              const copy = { ...prev };
                              delete copy[scene.id];
                              return copy;
                            });
                          }}
                          disabled={isRegen}
                          className="mt-1 w-full py-1.5 rounded-lg text-[11px] font-bold flex items-center justify-center gap-1.5 bg-amber-500/90 hover:bg-amber-400 text-slate-950 transition-all"
                        >
                          <RefreshCw className={`w-3 h-3 ${isRegen ? "animate-spin" : ""}`} />
                          <span>🎨 Vẽ Lại Cảnh Hoạt Hình</span>
                        </button>
                      </>
                    )}

                    {/* Voiceover Player */}
                    <button
                      onClick={() => toggleAudio(scene.id, scene.audio_url)}
                      className={`w-full py-1.5 px-2.5 rounded-lg border text-[11px] font-medium flex items-center justify-center gap-1.5 transition-all ${
                        isAudioPlaying
                          ? "bg-indigo-600/30 border-indigo-500 text-indigo-200"
                          : "bg-slate-900 border-slate-800 hover:border-slate-700 text-slate-300"
                      }`}
                    >
                      {isAudioPlaying ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                      <span>{isAudioPlaying ? "Đang đọc thoại..." : "Nghe giọng đọc"}</span>
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
