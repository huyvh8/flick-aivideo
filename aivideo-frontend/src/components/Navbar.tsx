"use client";

import React from "react";
import { TrendingUp, Sparkles, Play, RefreshCw } from "lucide-react";

interface NavbarProps {
  title: string;
  brandName?: string;
  ratio: string;
  apiStatus: "connected" | "checking" | "disconnected";
  onRenderClick: () => void;
  onWatchVideoClick?: () => void;
  hasRenderedVideo?: boolean;
  isRendering: boolean;
  renderProgress: number;
}

export function Navbar({
  title,
  brandName = "TKH CAPITAL",
  ratio,
  apiStatus,
  onRenderClick,
  onWatchVideoClick,
  hasRenderedVideo,
  isRendering,
  renderProgress,
}: NavbarProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-slate-800/90 bg-[#060A13]/90 backdrop-blur-md px-6 py-3 flex items-center justify-between">
      {/* Brand & Project Info */}
      <div className="flex items-center gap-3">
        <div className="p-2.5 bg-gradient-to-tr from-blue-600 to-amber-500 rounded-xl text-white shadow-lg shadow-blue-600/20">
          <TrendingUp className="w-5 h-5" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 rounded text-[11px] font-extrabold tracking-widest bg-amber-500/15 text-amber-300 border border-amber-500/30">
              {brandName}
            </span>
            <h1 className="font-bold text-sm tracking-tight text-white max-w-md truncate">
              {title || "Fintech Motion-Infographic Studio"}
            </h1>
            <span className="px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-slate-800 text-slate-300 border border-slate-700">
              {ratio}
            </span>
          </div>
          <p className="text-xs text-slate-400">
            Dark Navy Institutional Infographic Engine • Tự động tra cứu dữ liệu & Xuất MP4
          </p>
        </div>
      </div>

      {/* Actions & Status */}
      <div className="flex items-center gap-3">
        <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium border border-slate-800 bg-slate-900/60">
          <div
            className={`w-2 h-2 rounded-full ${
              apiStatus === "connected"
                ? "bg-emerald-500 animate-pulse"
                : apiStatus === "checking"
                ? "bg-amber-500 animate-spin"
                : "bg-rose-500"
            }`}
          />
          <span className="text-slate-300 text-[11px]">
            {apiStatus === "connected"
              ? "Engine Sẵn Sàng"
              : apiStatus === "checking"
              ? "Đang kết nối..."
              : "API Offline"}
          </span>
        </div>

        {hasRenderedVideo && onWatchVideoClick && (
          <button
            onClick={onWatchVideoClick}
            className="px-3.5 py-2 rounded-lg font-semibold text-xs flex items-center gap-1.5 bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 border border-emerald-500/40 transition-all"
          >
            <Play className="w-3.5 h-3.5 fill-emerald-400 text-emerald-400" />
            <span>Xem & Tải Video Đã Xuất</span>
          </button>
        )}

        <button
          onClick={onRenderClick}
          disabled={isRendering}
          className={`px-4 py-2 rounded-lg font-semibold text-xs flex items-center gap-2 shadow-lg transition-all ${
            isRendering
              ? "bg-amber-950/60 text-amber-300 border border-amber-700/50 cursor-not-allowed"
              : "bg-gradient-to-r from-amber-500 to-yellow-600 hover:from-amber-400 hover:to-yellow-500 text-slate-950 shadow-amber-500/20 active:scale-95"
          }`}
        >
          {isRendering ? (
            <>
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              <span>Đang Xuất MP4 ({renderProgress}%)</span>
            </>
          ) : (
            <>
              <Sparkles className="w-3.5 h-3.5" />
              <span>Xuất Lại Video (FFmpeg)</span>
            </>
          )}
        </button>
      </div>
    </header>
  );
}
