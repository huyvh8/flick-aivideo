"use client";

import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  FileText,
  Film,
  RefreshCw,
  X,
  Sparkles,
  AlertTriangle,
  Share2,
  Link2,
  Copy,
  Check,
  ShoppingBag,
  Clock,
} from "lucide-react";
import {
  ProjectData,
  OmnichannelStatus,
  MonetizationPack,
  getOmnichannelStatus,
  getTikTokAuthUrl,
  getYouTubeAuthUrl,
  connectInstagramCredentials,
  connectFacebookCredentials,
  connectWebhookConfig,
  getMonetizationKit,
  publishOmnichannel,
} from "@/lib/api";

interface RenderModalProps {
  isOpen: boolean;
  onClose: () => void;
  progress: number;
  status: "IDLE" | "RENDERING" | "COMPLETED" | "FAILED";
  videoUrl?: string;
  errorMessage?: string;
  projectData: ProjectData;
}

export function RenderModal({
  isOpen,
  onClose,
  progress,
  status,
  videoUrl,
  errorMessage,
  projectData,
}: RenderModalProps) {
  const [activeTab, setActiveTab] = useState<"publish" | "affiliate">("publish");
  const [omniStatus, setOmniStatus] = useState<OmnichannelStatus | null>(null);
  const [moneyPack, setMoneyPack] = useState<MonetizationPack | null>(null);

  const [selectedChannels, setSelectedChannels] = useState<string[]>([
    "tiktok",
    "youtube",
    "instagram",
    "facebook",
    "webhook",
  ]);
  const [tiktokMode, setTiktokMode] = useState<"inbox" | "publish">("inbox");
  const [youtubePrivacy, setYoutubePrivacy] = useState<"private" | "unlisted" | "public">("public");

  const [affiliateUrl, setAffiliateUrl] = useState("");
  const [storefrontUrl, setStorefrontUrl] = useState("");
  const [igUserId, setIgUserId] = useState("");
  const [igToken, setIgToken] = useState("");
  const [showIgForm, setShowIgForm] = useState(false);

  const [fbPageId, setFbPageId] = useState("");
  const [fbToken, setFbToken] = useState("");
  const [showFbForm, setShowFbForm] = useState(false);

  const [webhookUrl, setWebhookUrl] = useState("");
  const [showWebhookForm, setShowWebhookForm] = useState(false);

  const [isPublishing, setIsPublishing] = useState(false);
  const [publishSummary, setPublishSummary] = useState<Record<string, any> | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const isCompleted = status === "COMPLETED" || progress >= 100;
  const isFailed = status === "FAILED";

  useEffect(() => {
    if (isOpen && isCompleted && projectData?.project_id) {
      getOmnichannelStatus().then(setOmniStatus).catch(() => {});
      getMonetizationKit(projectData.project_id)
        .then((kit) => {
          if (kit) {
            setMoneyPack(kit);
            if (!affiliateUrl && kit.affiliate_url && !kit.affiliate_url.includes("your-affiliate-link")) {
              setAffiliateUrl(kit.affiliate_url);
            }
            if (!storefrontUrl && kit.storefront_url && !kit.storefront_url.includes("collshp.com/storefront")) {
              setStorefrontUrl(kit.storefront_url);
            }
          }
        })
        .catch(() => {});
    }
  }, [isOpen, isCompleted, projectData?.project_id]);

  if (!isOpen) return null;

  const copyText = (key: string, val: string) => {
    navigator.clipboard.writeText(val);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 1800);
  };

  const toggleChannel = (ch: string) => {
    setSelectedChannels((prev) =>
      prev.includes(ch) ? prev.filter((x) => x !== ch) : [...prev, ch]
    );
  };

  const handleConnectOAuth = async (platform: "tiktok" | "youtube") => {
    try {
      const url = platform === "tiktok" ? await getTikTokAuthUrl() : await getYouTubeAuthUrl();
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (err: any) {
      alert(err?.message || `Chưa cấu hình OAuth cho ${platform}`);
    }
  };

  const handleSaveInstagram = async () => {
    if (!igUserId.trim() || !igToken.trim()) return;
    try {
      await connectInstagramCredentials(igUserId.trim(), igToken.trim());
      setShowIgForm(false);
      const st = await getOmnichannelStatus();
      setOmniStatus(st);
    } catch (err: any) {
      alert(err?.message || "Lỗi lưu cấu hình Instagram");
    }
  };

  const handleSaveFacebook = async () => {
    if (!fbPageId.trim() || !fbToken.trim()) return;
    try {
      await connectFacebookCredentials(fbPageId.trim(), fbToken.trim());
      setShowFbForm(false);
      setOmniStatus(await getOmnichannelStatus());
    } catch (err: any) {
      alert(err?.message || "Lỗi lưu cấu hình Facebook Page");
    }
  };

  const handleSaveWebhook = async (urlToSave?: string) => {
    const target = (urlToSave ?? webhookUrl).trim();
    if (!target) return;
    try {
      await connectWebhookConfig(target);
      setShowWebhookForm(false);
      setOmniStatus(await getOmnichannelStatus());
    } catch (err: any) {
      alert(err?.message || "Lỗi lưu Webhook");
    }
  };

  const handleOmnichannelPublish = async () => {
    if (selectedChannels.length === 0) return;
    setIsPublishing(true);
    setPublishSummary(null);
    try {
      const res = await publishOmnichannel(projectData.project_id, {
        platforms: selectedChannels,
        tiktok_mode: tiktokMode,
        youtube_privacy: youtubePrivacy,
        affiliate_url: affiliateUrl.trim() || undefined,
        storefront_url: storefrontUrl.trim() || undefined,
      });
      setPublishSummary(res.results);
      if (res.monetization_pack) setMoneyPack(res.monetization_pack);
    } catch (err: any) {
      setPublishSummary({ error: { status: "failed", error: err?.message || "Lỗi đăng đa kênh" } });
    } finally {
      setIsPublishing(false);
    }
  };

  const getStageDescription = () => {
    if (isFailed) return "Quá trình render gặp sự cố";
    if (progress < 15) return "Đang chuẩn bị tài nguyên & khung hình 60 FPS...";
    if (progress < 60) return "Đang nội suy chuyển động 60 FPS Subpixel mướt mịn & ép phụ đề Karaoke...";
    if (progress < 80) return "Đang hòa âm giọng đọc đa vai + Nhạc nền Sidechain + SFX...";
    return "Đang đóng gói MP4 60 FPS & khởi tạo Bộ Caption + Phễu Affiliate Đa Kênh...";
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-md flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-2xl max-w-2xl w-full max-h-[92vh] overflow-hidden shadow-2xl flex flex-col">
        {/* Modal Header */}
        <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between bg-slate-950/70 shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="p-2 bg-amber-500/15 text-amber-400 rounded-lg border border-amber-500/25">
              <Film className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-bold text-sm text-white">
                Trung Tâm Xuất 60 FPS • Đăng Đa Kênh &amp; Kiếm Tiền Affiliate
              </h3>
              <p className="text-xs text-slate-400">
                1080×1920 @ 60 FPS Ultra Smooth • TikTok • YouTube Shorts • Instagram Reels
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="p-6 flex flex-col gap-5 overflow-y-auto">
          {/* Progress Header */}
          <div className="flex flex-col gap-2">
            <div className="flex justify-between items-center text-sm font-semibold">
              <span className="text-slate-200 flex items-center gap-2">
                {!isCompleted && !isFailed && <RefreshCw className="w-4 h-4 animate-spin text-amber-400" />}
                {isCompleted && <CheckCircle2 className="w-4 h-4 text-emerald-400" />}
                {isFailed && <AlertTriangle className="w-4 h-4 text-rose-400" />}
                {isCompleted ? "Hoàn tất Video 60 FPS + Gói Kiếm Tiền!" : isFailed ? "Render Thất bại" : "Đang kết xuất 60 FPS..."}
              </span>
              <span className="text-amber-400 font-mono text-base font-bold">{progress}%</span>
            </div>

            <div className="w-full bg-slate-950 rounded-full h-3 border border-slate-800 overflow-hidden p-0.5">
              <div
                className={`h-full rounded-full transition-all duration-500 ${
                  isCompleted
                    ? "bg-gradient-to-r from-emerald-500 to-amber-400"
                    : isFailed
                    ? "bg-rose-500"
                    : "bg-gradient-to-r from-amber-400 via-pink-500 to-indigo-500 animate-pulse"
                }`}
                style={{ width: `${Math.min(100, Math.max(6, progress))}%` }}
              />
            </div>
            <p className="text-xs text-slate-400">{getStageDescription()}</p>
          </div>

          {isFailed && (
            <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-800/60 text-xs text-rose-200">
              <strong>Lỗi:</strong> {errorMessage || "Có sự cố trong quá trình xử lý."}
            </div>
          )}

          {isCompleted && (
            <>
              {/* Download MP4 Bar */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <a
                  href={videoUrl || "#"}
                  target="_blank"
                  rel="noreferrer"
                  download={`${projectData.project_id}_60fps.mp4`}
                  className="py-2.5 px-4 bg-gradient-to-r from-amber-400 to-yellow-500 hover:from-amber-300 hover:to-yellow-400 text-slate-950 font-extrabold text-xs rounded-xl flex items-center justify-center gap-2 shadow-lg shadow-amber-500/20 transition-all"
                >
                  <Download className="w-4 h-4" />
                  <span>Tải / Xem Video MP4 (60 FPS Mượt)</span>
                </a>

                <div className="flex rounded-xl bg-slate-950 p-1 border border-slate-800">
                  <button
                    type="button"
                    onClick={() => setActiveTab("publish")}
                    className={`flex-1 py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all ${
                      activeTab === "publish" ? "bg-indigo-600 text-white" : "text-slate-400 hover:text-white"
                    }`}
                  >
                    <Share2 className="w-3.5 h-3.5" />
                    <span>Đăng Đa Kênh</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveTab("affiliate")}
                    className={`flex-1 py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all ${
                      activeTab === "affiliate" ? "bg-emerald-600 text-white" : "text-slate-400 hover:text-white"
                    }`}
                  >
                    <ShoppingBag className="w-3.5 h-3.5" />
                    <span>View &amp; Affiliate</span>
                  </button>
                </div>
              </div>

              {/* Affiliate Link Inputs (Shared across Publish & Affiliate Kit) */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 p-3 rounded-xl bg-slate-950/90 border border-slate-800">
                <div>
                  <label className="text-[10px] font-bold text-emerald-400 uppercase">
                    🔗 Link Affiliate (Shopee / TikTok / Sản phẩm):
                  </label>
                  <input
                    type="text"
                    placeholder="https://s.shopee.vn/..."
                    value={affiliateUrl}
                    onChange={(e) => setAffiliateUrl(e.target.value)}
                    className="w-full mt-1 bg-slate-900 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-emerald-500"
                  />
                </div>
                <div>
                  <label className="text-[10px] font-bold text-amber-300 uppercase">
                    🛍️ Tủ Đồ Bio Storefront (collshp.com / beacons):
                  </label>
                  <input
                    type="text"
                    placeholder="https://collshp.com/storefront"
                    value={storefrontUrl}
                    onChange={(e) => setStorefrontUrl(e.target.value)}
                    className="w-full mt-1 bg-slate-900 border border-slate-800 rounded-lg px-2.5 py-1.5 text-xs text-white focus:outline-none focus:border-amber-500"
                  />
                </div>
              </div>

              {activeTab === "publish" ? (
                <div className="flex flex-col gap-3">
                  {/* 3-Platform Cards */}
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                    {/* TikTok */}
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-col justify-between gap-2">
                      <div className="flex items-center justify-between">
                        <label className="flex items-center gap-2 text-xs font-bold text-white cursor-pointer">
                          <input
                            type="checkbox"
                            checked={selectedChannels.includes("tiktok")}
                            onChange={() => toggleChannel("tiktok")}
                            className="accent-pink-500"
                          />
                          TikTok
                        </label>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full ${
                            omniStatus?.tiktok.connected
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {omniStatus?.tiktok.connected ? "Đã nối" : "Chưa nối"}
                        </span>
                      </div>
                      {omniStatus?.tiktok.connected ? (
                        <select
                          value={tiktokMode}
                          onChange={(e) => setTiktokMode(e.target.value as "inbox" | "publish")}
                          className="bg-slate-900 border border-slate-800 rounded px-2 py-1 text-[11px] text-slate-200"
                        >
                          <option value="inbox">Đẩy vào Nháp (Inbox)</option>
                          <option value="publish">Đăng Công Khai</option>
                        </select>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleConnectOAuth("tiktok")}
                          className="py-1.5 px-2.5 rounded-lg bg-pink-600/25 hover:bg-pink-600/40 border border-pink-500/40 text-pink-200 text-[11px] font-semibold flex items-center justify-center gap-1"
                        >
                          <Link2 className="w-3 h-3" />
                          <span>Kết nối TikTok</span>
                        </button>
                      )}
                    </div>

                    {/* YouTube Shorts */}
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-col justify-between gap-2">
                      <div className="flex items-center justify-between">
                        <label className="flex items-center gap-2 text-xs font-bold text-white cursor-pointer">
                          <input
                            type="checkbox"
                            checked={selectedChannels.includes("youtube")}
                            onChange={() => toggleChannel("youtube")}
                            className="accent-red-500"
                          />
                          YouTube Shorts
                        </label>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full ${
                            omniStatus?.youtube.connected
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {omniStatus?.youtube.connected ? "Đã nối" : "Chưa nối"}
                        </span>
                      </div>
                      {omniStatus?.youtube.connected ? (
                        <select
                          value={youtubePrivacy}
                          onChange={(e) => setYoutubePrivacy(e.target.value as "private" | "unlisted" | "public")}
                          className="bg-slate-900 border border-slate-800 rounded px-2 py-1 text-[11px] text-slate-200"
                        >
                          <option value="public">Công khai (#Shorts)</option>
                          <option value="unlisted">Không công khai</option>
                          <option value="private">Riêng tư</option>
                        </select>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleConnectOAuth("youtube")}
                          className="py-1.5 px-2.5 rounded-lg bg-red-600/25 hover:bg-red-600/40 border border-red-500/40 text-red-200 text-[11px] font-semibold flex items-center justify-center gap-1"
                        >
                          <Link2 className="w-3 h-3" />
                          <span>Kết nối YouTube</span>
                        </button>
                      )}
                    </div>

                    {/* Instagram Reels */}
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-col justify-between gap-2">
                      <div className="flex items-center justify-between">
                        <label className="flex items-center gap-2 text-xs font-bold text-white cursor-pointer">
                          <input
                            type="checkbox"
                            checked={selectedChannels.includes("instagram")}
                            onChange={() => toggleChannel("instagram")}
                            className="accent-purple-500"
                          />
                          IG Reels
                        </label>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full ${
                            omniStatus?.instagram.connected
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {omniStatus?.instagram.connected ? "Đã nối" : "Chưa nối"}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => setShowIgForm((v) => !v)}
                        className="py-1.5 px-2.5 rounded-lg bg-purple-600/25 hover:bg-purple-600/40 border border-purple-500/40 text-purple-200 text-[11px] font-semibold flex items-center justify-center gap-1"
                      >
                        <Link2 className="w-3 h-3" />
                        <span>{omniStatus?.instagram.connected ? "Đổi Token IG" : "Gắn IG Graph"}</span>
                      </button>
                    </div>

                    {/* Facebook Page Reels */}
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-col justify-between gap-2">
                      <div className="flex items-center justify-between">
                        <label className="flex items-center gap-2 text-xs font-bold text-white cursor-pointer">
                          <input
                            type="checkbox"
                            checked={selectedChannels.includes("facebook")}
                            onChange={() => toggleChannel("facebook")}
                            className="accent-blue-500"
                          />
                          FB Page Reels
                        </label>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full ${
                            omniStatus?.facebook?.connected
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {omniStatus?.facebook?.connected ? "Đã nối" : "Chưa nối"}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => setShowFbForm((v) => !v)}
                        className="py-1.5 px-2.5 rounded-lg bg-blue-600/25 hover:bg-blue-600/40 border border-blue-500/40 text-blue-200 text-[11px] font-semibold flex items-center justify-center gap-1"
                      >
                        <Link2 className="w-3 h-3" />
                        <span>{omniStatus?.facebook?.connected ? "Đổi Page FB" : "Gắn FB Page"}</span>
                      </button>
                    </div>

                    {/* Universal Webhook (n8n / Make / Telegram) */}
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-col justify-between gap-2 sm:col-span-2">
                      <div className="flex items-center justify-between">
                        <label className="flex items-center gap-2 text-xs font-bold text-white cursor-pointer">
                          <input
                            type="checkbox"
                            checked={selectedChannels.includes("webhook")}
                            onChange={() => toggleChannel("webhook")}
                            className="accent-emerald-500"
                          />
                          Webhook Tự Động (n8n / Make / Telegram Bot)
                        </label>
                        <span
                          className={`text-[10px] px-2 py-0.5 rounded-full ${
                            omniStatus?.webhook?.connected
                              ? "bg-emerald-950 text-emerald-300 border border-emerald-800"
                              : "bg-slate-800 text-slate-400"
                          }`}
                        >
                          {omniStatus?.webhook?.connected ? "Sẵn sàng bắn" : "Chưa nối"}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleSaveWebhook("local")}
                          className="flex-1 py-1.5 px-2.5 rounded-lg bg-emerald-600/25 hover:bg-emerald-600/40 border border-emerald-500/40 text-emerald-200 text-[11px] font-semibold"
                        >
                          ⚡ Bật Local Webhook Test
                        </button>
                        <button
                          type="button"
                          onClick={() => setShowWebhookForm((v) => !v)}
                          className="py-1.5 px-2.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-semibold"
                        >
                          Nhập URL n8n/Make
                        </button>
                      </div>
                    </div>
                  </div>

                  {showFbForm && (
                    <div className="p-3 rounded-xl bg-slate-950 border border-blue-500/40 flex flex-col gap-2">
                      <span className="text-[11px] font-bold text-blue-300">
                        Cấu hình Facebook Page ID &amp; Page Access Token (upload thẳng MP4 60FPS lên FB Reels + bình luận link):
                      </span>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <input
                          type="text"
                          placeholder="Facebook Page ID"
                          value={fbPageId}
                          onChange={(e) => setFbPageId(e.target.value)}
                          className="bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                        />
                        <input
                          type="password"
                          placeholder="Facebook Page Access Token"
                          value={fbToken}
                          onChange={(e) => setFbToken(e.target.value)}
                          className="bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <button
                        type="button"
                        onClick={handleSaveFacebook}
                        className="self-end px-3 py-1 rounded bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold"
                      >
                        Lưu kết nối FB Reels
                      </button>
                    </div>
                  )}

                  {showWebhookForm && (
                    <div className="p-3 rounded-xl bg-slate-950 border border-emerald-500/40 flex flex-col gap-2">
                      <span className="text-[11px] font-bold text-emerald-300">
                        URL Webhook nhận tự động gói Video 60FPS + Caption 4 trang (n8n / Make / Zapier / Telegram):
                      </span>
                      <div className="flex gap-2">
                        <input
                          type="text"
                          placeholder="https://your-n8n.app/webhook/autopost..."
                          value={webhookUrl}
                          onChange={(e) => setWebhookUrl(e.target.value)}
                          className="flex-1 bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                        />
                        <button
                          type="button"
                          onClick={() => handleSaveWebhook()}
                          className="px-3 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
                        >
                          Lưu URL
                        </button>
                      </div>
                    </div>
                  )}

                  {showIgForm && (
                    <div className="p-3 rounded-xl bg-slate-950 border border-purple-500/40 flex flex-col gap-2">
                      <span className="text-[11px] font-bold text-purple-300">
                        Cấu hình Instagram Business Account ID &amp; Graph Access Token (tự đăng Reels + ghim bình luận Affiliate):
                      </span>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <input
                          type="text"
                          placeholder="IG Business User ID (VD: 1784140...)"
                          value={igUserId}
                          onChange={(e) => setIgUserId(e.target.value)}
                          className="bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                        />
                        <input
                          type="password"
                          placeholder="Meta Graph Access Token"
                          value={igToken}
                          onChange={(e) => setIgToken(e.target.value)}
                          className="bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-white"
                        />
                      </div>
                      <button
                        type="button"
                        onClick={handleSaveInstagram}
                        className="self-end px-3 py-1 rounded bg-purple-600 hover:bg-purple-500 text-white text-xs font-bold"
                      >
                        Lưu kết nối IG
                      </button>
                    </div>
                  )}

                  <button
                    type="button"
                    disabled={isPublishing || selectedChannels.length === 0}
                    onClick={handleOmnichannelPublish}
                    className="w-full py-3 px-4 rounded-xl bg-gradient-to-r from-pink-600 via-purple-600 to-indigo-600 hover:opacity-95 disabled:opacity-40 text-white text-xs font-extrabold flex items-center justify-center gap-2 shadow-lg shadow-purple-600/25 transition-all"
                  >
                    {isPublishing ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Share2 className="w-4 h-4" />}
                    <span>
                      {isPublishing
                        ? "Đang đồng bộ lên các nền tảng..."
                        : `🚀 Đăng Tự Động Lên ${selectedChannels.length} Nền Tảng Đã Chọn + Xuất Gói Affiliate`}
                    </span>
                  </button>

                  {publishSummary && (
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-col gap-1.5 text-[11px]">
                      {Object.entries(publishSummary).map(([plat, info]: [string, any]) => (
                        <div key={plat} className="flex items-start justify-between gap-2">
                          <span className="font-bold uppercase text-slate-300">{plat}:</span>
                          <span className={info?.status === "published" || info?.status === "inbox" ? "text-emerald-400" : "text-amber-300"}>
                            {info?.message || info?.error || JSON.stringify(info)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                /* Tab 2: View Hooks & @namphuongdays Affiliate Funnel Kit */
                moneyPack && (
                  <div className="flex flex-col gap-3 text-xs">
                    {/* 3 Viral Hooks */}
                    <div className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-col gap-2">
                      <span className="font-bold text-amber-300 uppercase text-[11px]">
                        🔥 3 Câu Hook 3 Giây Đầu Giữ Chân View (A/B Test):
                      </span>
                      {moneyPack.viral_hooks_3s.map((h, i) => (
                        <div key={i} className="flex items-center justify-between gap-2 bg-slate-900/90 p-2 rounded-lg border border-slate-800/80">
                          <span className="text-slate-200 text-[11px]">{h}</span>
                          <button
                            type="button"
                            onClick={() => copyText(`hook_${i}`, h)}
                            className="shrink-0 px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[10px] flex items-center gap-1"
                          >
                            {copiedKey === `hook_${i}` ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                            Copy
                          </button>
                        </div>
                      ))}
                    </div>

                    {/* Platform Copy */}
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      {(["tiktok", "youtube", "instagram"] as const).map((plat) => {
                        const content =
                          plat === "youtube"
                            ? `${moneyPack.platforms.youtube.title}\n\n${moneyPack.platforms.youtube.description}`
                            : moneyPack.platforms[plat].caption;
                        return (
                          <div key={plat} className="p-2.5 rounded-xl bg-slate-950 border border-slate-800 flex flex-col gap-2">
                            <div className="flex items-center justify-between">
                              <span className="font-bold uppercase text-[10px] text-indigo-300">{plat} Copy</span>
                              <button
                                type="button"
                                onClick={() => copyText(`cap_${plat}`, content)}
                                className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-[10px] text-slate-200 flex items-center gap-1"
                              >
                                {copiedKey === `cap_${plat}` ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                                Copy
                              </button>
                            </div>
                            <p className="text-[10px] text-slate-400 line-clamp-4 whitespace-pre-line">{content}</p>
                          </div>
                        );
                      })}
                    </div>

                    {/* 'Xin In4' Comment Auto-Replies */}
                    <div className="p-3 rounded-xl bg-emerald-950/20 border border-emerald-500/30 flex flex-col gap-2">
                      <span className="font-bold text-emerald-300 uppercase text-[11px]">
                        💬 Bộ Trả Lời Bình Luận &ldquo;Xin {moneyPack.cta_keyword}&rdquo; Chốt Đơn Affiliate (Kiểu @namphuongdays):
                      </span>
                      {moneyPack.comment_auto_replies.map((rep, idx) => (
                        <div key={idx} className="flex items-center justify-between gap-2 bg-slate-950/90 p-2 rounded-lg border border-slate-800">
                          <span className="text-[11px] text-slate-200 truncate">{rep}</span>
                          <button
                            type="button"
                            onClick={() => copyText(`rep_${idx}`, rep)}
                            className="shrink-0 px-2 py-1 rounded bg-emerald-600/30 hover:bg-emerald-600/50 text-emerald-200 text-[10px] flex items-center gap-1"
                          >
                            {copiedKey === `rep_${idx}` ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                            Copy
                          </button>
                        </div>
                      ))}
                    </div>

                    {/* Prime Posting Slots */}
                    <div className="p-2.5 rounded-xl bg-slate-950 border border-slate-800 flex flex-wrap items-center gap-2">
                      <span className="text-[10px] font-bold text-slate-400 flex items-center gap-1">
                        <Clock className="w-3 h-3 text-amber-400" />
                        Giờ vàng đẩy View VN:
                      </span>
                      {moneyPack.prime_posting_hours_vn.map((s, idx) => (
                        <span key={idx} className="text-[10px] px-2 py-0.5 rounded bg-slate-900 border border-slate-800 text-amber-300" title={s.reason}>
                          {s.slot}
                        </span>
                      ))}
                    </div>
                  </div>
                )
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-slate-800 bg-slate-950 flex justify-end shrink-0">
          <button
            onClick={onClose}
            className="px-4 py-1.5 rounded-lg text-xs font-medium text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            {isCompleted ? "Đóng lại" : "Chạy trong nền"}
          </button>
        </div>
      </div>
    </div>
  );
}
