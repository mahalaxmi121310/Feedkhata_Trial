"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  API_BASE_URL,
  ApiError,
  adminLogin,
  getAdminToken,
  setAdminSession,
} from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("admin@feedkhata.com");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (getAdminToken()) {
      router.replace("/");
    }
  }, [router]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await adminLogin(email.trim(), password);
      setAdminSession(res.access_token, res.email);
      router.replace("/");
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Something went wrong while signing in.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-[#F2FAF7]">
      <div className="w-full max-w-md bg-white rounded-3xl shadow-xl shadow-[#0891B2]/10 border border-[#DFEDE7] overflow-hidden">
        <div
          className="px-7 py-8 text-white"
          style={{
            background: "linear-gradient(135deg, #0B9A6A 0%, #0891B2 100%)",
          }}
        >
          <div className="w-14 h-14 rounded-2xl bg-[#D9F36B] flex items-center justify-center text-3xl shadow-md mb-4">
            🌾
          </div>
          <h1 className="text-2xl font-extrabold tracking-tight">
            Feedkhata Admin
          </h1>
          <p className="text-sm text-[#E8FFF5] mt-1">
            Sign in with your administrator credentials
          </p>
        </div>

        <form onSubmit={handleSubmit} className="p-7 space-y-5">
          <div>
            <label
              htmlFor="email"
              className="block text-xs font-semibold text-[#6B7C75] mb-1.5"
            >
              Admin email
            </label>
            <input
              id="email"
              type="email"
              required
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@feedkhata.com"
              className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-4 py-3 text-sm text-[#12261F] focus:outline-none focus:ring-2 focus:ring-[#0B9A6A]/40 focus:border-[#0B9A6A]"
            />
          </div>

          <div>
            <label
              htmlFor="password"
              className="block text-xs font-semibold text-[#6B7C75] mb-1.5"
            >
              Password
            </label>
            <div className="relative">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter admin password"
                className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-4 py-3 pr-12 text-sm text-[#12261F] focus:outline-none focus:ring-2 focus:ring-[#0B9A6A]/40 focus:border-[#0B9A6A]"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-base px-1.5 py-1 text-[#6B7C75] hover:text-[#12261F]"
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? "🙈" : "👁"}
              </button>
            </div>
          </div>

          {error && (
            <div className="rounded-xl bg-[#E5484D]/10 border border-[#E5484D]/25 px-4 py-3 text-sm text-[#B91C1C] font-medium">
              ⚠️ {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl py-3.5 text-sm font-extrabold text-white shadow-lg shadow-[#0891B2]/25 transition active:scale-[0.98] disabled:opacity-50"
            style={{
              background: "linear-gradient(135deg, #0B9A6A 0%, #0891B2 100%)",
            }}
          >
            {loading ? "Signing in..." : "Log in"}
          </button>

          <p className="text-[11px] text-center text-[#6B7C75] pt-1">
            API: <span className="font-mono">{API_BASE_URL}</span>
          </p>
        </form>
      </div>
    </div>
  );
}
