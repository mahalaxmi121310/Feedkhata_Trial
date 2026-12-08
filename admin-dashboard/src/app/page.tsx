"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  API_BASE_URL,
  AdminUser,
  ApiError,
  UsersSummary,
  clearAdminSession,
  createUser,
  getAdminEmail,
  getAdminToken,
  listUsers,
  resetUserPassword,
  updateUserStatus,
} from "@/lib/api";

type StatusFilter = "all" | "active" | "blocked";

function generateStrongPassword(length = 14): string {
  const chars =
    "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%&*";
  const arr = new Uint32Array(length);
  crypto.getRandomValues(arr);
  return Array.from(arr, (n) => chars[n % chars.length]).join("");
}

function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export default function AdminDashboardPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [adminEmail, setAdminEmail] = useState<string>("");

  const [users, setUsers] = useState<AdminUser[]>([]);
  const [summary, setSummary] = useState<UsersSummary>({
    total: 0,
    active: 0,
    blocked: 0,
  });
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [toast, setToast] = useState<{ text: string; isError?: boolean } | null>(
    null
  );

  // Modals
  const [showCreate, setShowCreate] = useState(false);
  const [resetTarget, setResetTarget] = useState<AdminUser | null>(null);
  const [toggleTarget, setToggleTarget] = useState<AdminUser | null>(null);
  const [submitting, setSubmitting] = useState(false);

  // Create form state
  const [newName, setNewName] = useState("");
  const [newShopName, setNewShopName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [showNewPw, setShowNewPw] = useState(false);

  // Reset password state
  const [resetPw, setResetPw] = useState("");
  const [showResetPw, setShowResetPw] = useState(false);

  const showToast = useCallback((text: string, isError = false) => {
    setToast({ text, isError });
    window.setTimeout(() => {
      setToast((prev) => (prev?.text === text ? null : prev));
    }, 3200);
  }, []);

  const handleUnauthorized = useCallback(() => {
    clearAdminSession();
    router.replace("/login");
  }, [router]);

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listUsers({ search, status: statusFilter });
      setUsers(data.items);
      setSummary(data.summary);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load logins");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, handleUnauthorized]);

  useEffect(() => {
    const token = getAdminToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    setAdminEmail(getAdminEmail() || "admin");
    setReady(true);
  }, [router]);

  useEffect(() => {
    if (!ready) return;
    const t = window.setTimeout(() => {
      fetchUsers();
    }, 200);
    return () => window.clearTimeout(t);
  }, [ready, fetchUsers]);

  async function handleCreateSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (newPassword.length < 12) {
      showToast("Password must be at least 12 characters", true);
      return;
    }
    setSubmitting(true);
    try {
      await createUser({
        name: newName.trim(),
        shop_name: newShopName.trim(),
        email: newEmail.trim(),
        phone: newPhone.trim() || undefined,
        password: newPassword,
      });
      setShowCreate(false);
      setNewName("");
      setNewShopName("");
      setNewEmail("");
      setNewPhone("");
      setNewPassword("");
      showToast("New login created");
      fetchUsers();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }
      showToast(
        err instanceof Error ? err.message : "Failed to create login",
        true
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmToggle() {
    if (!toggleTarget) return;
    setSubmitting(true);
    const nextActive = !toggleTarget.is_active;
    try {
      await updateUserStatus(toggleTarget.id, nextActive);
      setToggleTarget(null);
      showToast(nextActive ? "Login unblocked" : "Login blocked & sessions revoked");
      fetchUsers();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }
      showToast(
        err instanceof Error ? err.message : "Failed to update status",
        true
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResetPassword(e: React.FormEvent) {
    e.preventDefault();
    if (!resetTarget) return;
    if (resetPw.length < 12) {
      showToast("New password must be at least 12 characters", true);
      return;
    }
    setSubmitting(true);
    try {
      await resetUserPassword(resetTarget.id, resetPw);
      setResetTarget(null);
      setResetPw("");
      showToast("Password updated & active sessions revoked");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleUnauthorized();
        return;
      }
      showToast(
        err instanceof Error ? err.message : "Failed to reset password",
        true
      );
    } finally {
      setSubmitting(false);
    }
  }

  if (!ready) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F2FAF7] text-sm text-[#6B7C75]">
        Loading...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F2FAF7] text-[#12261F]">
      {/* Header */}
      <header
        className="text-white shadow-lg shadow-[#0891B2]/20"
        style={{
          background: "linear-gradient(135deg, #0B9A6A 0%, #0891B2 100%)",
        }}
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#D9F36B] flex items-center justify-center text-xl shadow">
              🌾
            </div>
            <div>
              <h1 className="text-lg font-extrabold leading-tight">
                Feedkhata Admin
              </h1>
              <p className="text-xs text-[#E8FFF5]">{adminEmail}</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden md:inline-block text-xs bg-white/15 px-3 py-1.5 rounded-full font-mono">
              {API_BASE_URL}
            </span>
            <button
              onClick={handleUnauthorized}
              className="rounded-xl bg-white/15 hover:bg-white/25 px-4 py-2 text-xs font-bold transition"
            >
              Log out
            </button>
          </div>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-4 sm:px-6 py-6 space-y-6">
        {/* Stat cards */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="rounded-2xl bg-white border border-[#DFEDE7] p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#6B7C75]">
                Total logins
              </span>
              <span className="text-xl">👥</span>
            </div>
            <p className="text-3xl font-extrabold mt-2">{summary.total}</p>
          </div>

          <div className="rounded-2xl bg-[#0B9A6A]/10 border border-[#0B9A6A]/20 p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#0A6B52]">
                Active
              </span>
              <span className="text-xl">✅</span>
            </div>
            <p className="text-3xl font-extrabold text-[#0A6B52] mt-2">
              {summary.active}
            </p>
          </div>

          <div className="rounded-2xl bg-[#E5484D]/10 border border-[#E5484D]/20 p-5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#B91C1C]">
                Blocked
              </span>
              <span className="text-xl">🚫</span>
            </div>
            <p className="text-3xl font-extrabold text-[#E5484D] mt-2">
              {summary.blocked}
            </p>
          </div>
        </div>

        {/* Toolbar */}
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 flex-1">
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="🔍 Search by name, email, shop or phone..."
              className="w-full sm:max-w-xs rounded-xl border border-[#DFEDE7] bg-white px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#0B9A6A]/35 focus:border-[#0B9A6A]"
            />
            <div className="inline-flex rounded-xl bg-[#DFEDE7] p-1 self-start">
              {(["all", "active", "blocked"] as StatusFilter[]).map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setStatusFilter(f)}
                  className={`px-3.5 py-1.5 rounded-lg text-xs font-bold capitalize transition ${
                    statusFilter === f
                      ? "bg-white text-[#0B9A6A] shadow-sm"
                      : "text-[#12261F]/70 hover:text-[#12261F]"
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowCreate(true)}
            className="rounded-xl px-5 py-2.5 text-sm font-extrabold text-white shadow-md shadow-[#0891B2]/25 transition active:scale-[0.98]"
            style={{
              background: "linear-gradient(135deg, #0B9A6A 0%, #0891B2 100%)",
            }}
          >
            ＋ Create login
          </button>
        </div>

        {/* Error banner */}
        {error && (
          <div className="rounded-2xl bg-[#E5484D]/10 border border-[#E5484D]/25 px-5 py-4 text-sm text-[#B91C1C] flex items-center justify-between gap-4">
            <span>⚠️ {error}</span>
            <button
              type="button"
              onClick={fetchUsers}
              className="text-xs font-bold underline shrink-0"
            >
              Retry
            </button>
          </div>
        )}

        {/* Users table */}
        <div className="rounded-2xl bg-white border border-[#DFEDE7] shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#DFEDE7] bg-[#F8FCFA] text-[11px] uppercase tracking-wider text-[#6B7C75]">
                  <th className="py-3.5 px-5 font-bold">Owner / Login</th>
                  <th className="py-3.5 px-4 font-bold">Shop</th>
                  <th className="py-3.5 px-4 font-bold">Phone</th>
                  <th className="py-3.5 px-4 font-bold">Status</th>
                  <th className="py-3.5 px-4 font-bold">Created</th>
                  <th className="py-3.5 px-5 font-bold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#DFEDE7] text-sm">
                {loading ? (
                  <tr>
                    <td colSpan={6} className="py-12 text-center text-[#6B7C75]">
                      Loading logins...
                    </td>
                  </tr>
                ) : users.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-14 text-center">
                      <div className="text-3xl mb-2">👤</div>
                      <p className="font-bold text-[#12261F]">
                        No logins found
                      </p>
                      <p className="text-xs text-[#6B7C75] mt-1">
                        Create a new application login or adjust your filter.
                      </p>
                    </td>
                  </tr>
                ) : (
                  users.map((u) => (
                    <tr key={u.id} className="hover:bg-[#F8FCFA] transition">
                      <td className="py-3.5 px-5">
                        <div className="font-bold text-[#12261F]">{u.name}</div>
                        <div className="text-xs text-[#6B7C75]">{u.email}</div>
                      </td>
                      <td className="py-3.5 px-4 font-medium">{u.shop_name}</td>
                      <td className="py-3.5 px-4 text-[#6B7C75]">
                        {u.phone || "—"}
                      </td>
                      <td className="py-3.5 px-4">
                        {u.is_active ? (
                          <span className="inline-flex items-center px-2.5 py-0.5 rounded-lg text-xs font-extrabold bg-[#0B9A6A]/15 text-[#1D6B45]">
                            Active
                          </span>
                        ) : (
                          <span className="inline-flex items-center px-2.5 py-0.5 rounded-lg text-xs font-extrabold bg-[#E5484D]/15 text-[#E5484D]">
                            Blocked
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-xs text-[#6B7C75]">
                        {formatDate(u.created_at)}
                      </td>
                      <td className="py-3.5 px-5 text-right space-x-2 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => {
                            setResetTarget(u);
                            setResetPw("");
                          }}
                          className="rounded-lg border border-[#DFEDE7] hover:bg-[#F2FAF7] px-3 py-1.5 text-xs font-bold text-[#12261F] transition"
                        >
                          Reset password
                        </button>
                        <button
                          type="button"
                          onClick={() => setToggleTarget(u)}
                          className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                            u.is_active
                              ? "bg-[#E5484D]/10 text-[#E5484D] hover:bg-[#E5484D]/20"
                              : "bg-[#0B9A6A]/15 text-[#0A6B52] hover:bg-[#0B9A6A]/25"
                          }`}
                        >
                          {u.is_active ? "Block" : "Unblock"}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </main>

      {/* Create Login Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-white rounded-3xl shadow-2xl border border-[#DFEDE7] p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-extrabold">Create new login</h2>
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className="text-[#6B7C75] hover:text-[#12261F] text-lg px-2"
              >
                ✕
              </button>
            </div>
            <form onSubmit={handleCreateSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-[#6B7C75] mb-1">
                  Owner name
                </label>
                <input
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. Suresh Patil"
                  className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-3.5 py-2.5 text-sm focus:outline-none focus:border-[#0B9A6A]"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#6B7C75] mb-1">
                  Shop name
                </label>
                <input
                  required
                  value={newShopName}
                  onChange={(e) => setNewShopName(e.target.value)}
                  placeholder="e.g. Patil Feed Centre"
                  className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-3.5 py-2.5 text-sm focus:outline-none focus:border-[#0B9A6A]"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#6B7C75] mb-1">
                  Login email
                </label>
                <input
                  type="email"
                  required
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  placeholder="owner@shop.com"
                  className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-3.5 py-2.5 text-sm focus:outline-none focus:border-[#0B9A6A]"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#6B7C75] mb-1">
                  Phone (optional)
                </label>
                <input
                  value={newPhone}
                  onChange={(e) => setNewPhone(e.target.value)}
                  placeholder="9822000000"
                  className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-3.5 py-2.5 text-sm focus:outline-none focus:border-[#0B9A6A]"
                />
              </div>
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="text-xs font-semibold text-[#6B7C75]">
                    Password (min 12 chars)
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setNewPassword(generateStrongPassword());
                      setShowNewPw(true);
                    }}
                    className="text-xs font-bold text-[#0B9A6A] hover:underline"
                  >
                    Generate
                  </button>
                </div>
                <div className="relative">
                  <input
                    type={showNewPw ? "text" : "password"}
                    required
                    minLength={12}
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="At least 12 characters"
                    className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-3.5 py-2.5 pr-11 text-sm focus:outline-none focus:border-[#0B9A6A]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowNewPw((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-sm text-[#6B7C75]"
                  >
                    {showNewPw ? "🙈" : "👁"}
                  </button>
                </div>
              </div>
              <div className="flex gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="flex-1 rounded-xl border border-[#DFEDE7] py-2.5 text-sm font-bold text-[#12261F]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 rounded-xl py-2.5 text-sm font-extrabold text-white disabled:opacity-50"
                  style={{
                    background:
                      "linear-gradient(135deg, #0B9A6A 0%, #0891B2 100%)",
                  }}
                >
                  {submitting ? "Creating..." : "Create login"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Block / Unblock Confirmation Modal */}
      {toggleTarget && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <div className="w-full max-w-sm bg-white rounded-3xl shadow-2xl border border-[#DFEDE7] p-6">
            <h2 className="text-lg font-extrabold">
              {toggleTarget.is_active ? "Block login?" : "Unblock login?"}
            </h2>
            <p className="text-sm text-[#6B7C75] mt-2">
              {toggleTarget.is_active
                ? `${toggleTarget.name} (${toggleTarget.email}) will be blocked from signing in and all active sessions will be revoked.`
                : `${toggleTarget.name} (${toggleTarget.email}) will be able to sign in again.`}
            </p>
            <div className="flex gap-3 mt-6">
              <button
                type="button"
                onClick={() => setToggleTarget(null)}
                className="flex-1 rounded-xl border border-[#DFEDE7] py-2.5 text-sm font-bold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={handleConfirmToggle}
                className={`flex-1 rounded-xl py-2.5 text-sm font-extrabold text-white disabled:opacity-50 ${
                  toggleTarget.is_active ? "bg-[#E5484D]" : "bg-[#0B9A6A]"
                }`}
              >
                {submitting
                  ? "Saving..."
                  : toggleTarget.is_active
                  ? "Block"
                  : "Unblock"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Reset Password Modal */}
      {resetTarget && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <div className="w-full max-w-sm bg-white rounded-3xl shadow-2xl border border-[#DFEDE7] p-6">
            <h2 className="text-lg font-extrabold">Reset password</h2>
            <p className="text-xs text-[#6B7C75] mt-1">
              {resetTarget.name} · {resetTarget.email}
            </p>
            <form onSubmit={handleResetPassword} className="mt-4 space-y-4">
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="text-xs font-semibold text-[#6B7C75]">
                    New password (min 12 chars)
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setResetPw(generateStrongPassword());
                      setShowResetPw(true);
                    }}
                    className="text-xs font-bold text-[#0B9A6A] hover:underline"
                  >
                    Generate
                  </button>
                </div>
                <div className="relative">
                  <input
                    type={showResetPw ? "text" : "password"}
                    required
                    minLength={12}
                    value={resetPw}
                    onChange={(e) => setResetPw(e.target.value)}
                    placeholder="At least 12 characters"
                    className="w-full rounded-xl border border-[#DFEDE7] bg-[#F8FCFA] px-3.5 py-2.5 pr-11 text-sm focus:outline-none focus:border-[#0B9A6A]"
                  />
                  <button
                    type="button"
                    onClick={() => setShowResetPw((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-sm text-[#6B7C75]"
                  >
                    {showResetPw ? "🙈" : "👁"}
                  </button>
                </div>
              </div>
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => setResetTarget(null)}
                  className="flex-1 rounded-xl border border-[#DFEDE7] py-2.5 text-sm font-bold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="flex-1 rounded-xl py-2.5 text-sm font-extrabold text-white disabled:opacity-50"
                  style={{
                    background:
                      "linear-gradient(135deg, #0B9A6A 0%, #0891B2 100%)",
                  }}
                >
                  {submitting ? "Updating..." : "Update"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 rounded-2xl bg-[#12261F] text-white px-5 py-3 text-sm font-semibold shadow-xl">
          {toast.isError ? `⚠️ ${toast.text}` : toast.text}
        </div>
      )}
    </div>
  );
}
