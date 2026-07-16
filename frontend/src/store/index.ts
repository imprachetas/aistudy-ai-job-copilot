import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface User { id: string; email: string; full_name?: string; role: string }

interface AuthState {
  token:    string | null
  user:     User | null
  setAuth:  (token: string, user: User) => void
  clearAuth:() => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      token:     null,
      user:      null,
      setAuth:   (token, user) => {
        localStorage.setItem('access_token', token)
        set({ token, user })
      },
      clearAuth: () => {
        localStorage.removeItem('access_token')
        set({ token: null, user: null })
      },
    }),
    { name: 'copilot-auth', partialize: (s) => ({ token: s.token, user: s.user }) }
  )
)

interface UIState {
  sidebarOpen: boolean
  toggleSidebar: () => void
  activeJobId:   string | null
  setActiveJob:  (id: string | null) => void
}

export const useUIStore = create<UIState>((set) => ({
  sidebarOpen:   true,
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
  activeJobId:   null,
  setActiveJob:  (id) => set({ activeJobId: id }),
}))
