<script setup lang="ts">
const links = [
  { label: '文档', href: '#' },
  { label: 'API', href: '#' },
  { label: 'GitHub', href: '#' },
  { label: '社区', href: '#' },
]

const socials = [
  { label: 'X', icon: 'M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z' },
  { label: 'Discord', icon: 'M20.317 4.37a19.791 19.791 0 00-4.885-1.515.074.074 0 00-.079.037c-.21.375-.444.864-.608 1.25a18.27 18.27 0 00-5.487 0 12.64 12.64 0 00-.617-1.25.077.077 0 00-.079-.037A19.736 19.736 0 003.677 4.37a.07.07 0 00-.032.027C.533 9.046-.32 13.58.099 18.057a.082.082 0 00.031.057 19.9 19.9 0 005.993 3.03.078.078 0 00.084-.028 14.09 14.09 0 001.226-1.994.076.076 0 00-.041-.106 13.107 13.107 0 01-1.872-.892.077.077 0 01-.008-.128 10.2 10.2 0 00.372-.292.074.074 0 01.077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 01.078.01c.12.098.246.198.373.292a.077.077 0 01-.006.127 12.299 12.299 0 01-1.873.892.077.077 0 00-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 00.084.028 19.839 19.839 0 006.002-3.03.077.077 0 00.032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 00-.031-.03zM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418z' },
  { label: 'GitHub', icon: 'M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z' },
]
</script>

<template>
  <footer class="relative py-16 border-t border-sci-border">
    <div class="absolute inset-0 sci-grid-bg opacity-10" />

    <div class="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div class="grid grid-cols-1 md:grid-cols-3 gap-12">
        <!-- Brand -->
        <div>
          <div class="flex items-center gap-2 mb-4">
            <div class="relative w-8 h-8">
              <div class="absolute inset-0 border-2 border-sci-cyan rotate-45" />
              <div class="absolute inset-1 border border-sci-cyan/50 rotate-45" />
            </div>
            <span class="font-orbitron font-bold text-lg tracking-wider text-sci-cyan text-glow-cyan">
              NEXUS
            </span>
          </div>
          <p class="text-sci-text-dim font-rajdhani text-sm leading-relaxed">
            连接人类与人工智能的未来桥梁，构建数字与现实的融合世界。
          </p>
        </div>

        <!-- Links -->
        <div>
          <h4 class="font-orbitron text-sm text-sci-cyan tracking-widest mb-4">RESOURCES</h4>
          <ul class="space-y-2">
            <li v-for="link in links" :key="link.label">
              <a
                :href="link.href"
                class="text-sci-text-dim hover:text-sci-cyan transition-colors duration-300 font-rajdhani text-sm"
              >
                {{ link.label }}
              </a>
            </li>
          </ul>
        </div>

        <!-- Social -->
        <div>
          <h4 class="font-orbitron text-sm text-sci-cyan tracking-widest mb-4">NETWORK</h4>
          <div class="flex gap-3">
            <a
              v-for="social in socials"
              :key="social.label"
              href="#"
              class="w-10 h-10 flex items-center justify-center border border-sci-border text-sci-text-dim hover:text-sci-cyan hover:border-sci-cyan transition-all duration-300"
              :aria-label="social.label"
            >
              <svg class="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                <path :d="social.icon" />
              </svg>
            </a>
          </div>
        </div>
      </div>

      <!-- Bottom bar -->
      <div class="mt-12 pt-8 border-t border-sci-border flex flex-col sm:flex-row items-center justify-between gap-4">
        <p class="text-xs font-orbitron text-sci-text-dim tracking-wider">
          © 2024 NEXUS PROTOCOL. ALL RIGHTS RESERVED.
        </p>
        <div class="flex items-center gap-2 text-xs font-orbitron text-sci-text-dim">
          <span class="w-2 h-2 bg-sci-green rounded-full animate-pulse" />
          <span>SYSTEM OPERATIONAL</span>
        </div>
      </div>
    </div>
  </footer>
</template>
