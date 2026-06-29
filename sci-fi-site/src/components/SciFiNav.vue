<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'

const isScrolled = ref(false)
const isMobileMenuOpen = ref(false)

const navItems = [
  { label: '首页', href: '#hero' },
  { label: '技术', href: '#features' },
  { label: '时间线', href: '#timeline' },
  { label: '数据', href: '#stats' },
  { label: '联系', href: '#contact' },
]

const handleScroll = () => {
  isScrolled.value = window.scrollY > 50
}

onMounted(() => {
  window.addEventListener('scroll', handleScroll)
})

onUnmounted(() => {
  window.removeEventListener('scroll', handleScroll)
})
</script>

<template>
  <nav
    :class="[
      'fixed top-0 left-0 right-0 z-50 transition-all duration-500',
      isScrolled
        ? 'bg-sci-bg/90 backdrop-blur-md border-b border-sci-border'
        : 'bg-transparent'
    ]"
  >
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div class="flex items-center justify-between h-16">
        <!-- Logo -->
        <a href="#hero" class="flex items-center gap-2 group">
          <div class="relative w-8 h-8">
            <div class="absolute inset-0 border-2 border-sci-cyan rotate-45 group-hover:rotate-[225deg] transition-transform duration-700"></div>
            <div class="absolute inset-1 border border-sci-cyan/50 rotate-45 group-hover:rotate-[-135deg] transition-transform duration-700"></div>
          </div>
          <span class="font-orbitron font-bold text-lg tracking-wider text-sci-cyan text-glow-cyan">
            NEXUS
          </span>
        </a>

        <!-- Desktop Nav -->
        <div class="hidden md:flex items-center gap-1">
          <a
            v-for="item in navItems"
            :key="item.href"
            :href="item.href"
            class="relative px-4 py-2 text-sm font-rajdhani font-medium text-sci-text-dim hover:text-sci-cyan transition-colors duration-300 group"
          >
            <span class="relative z-10">{{ item.label }}</span>
            <span class="absolute bottom-0 left-1/2 -translate-x-1/2 w-0 h-px bg-sci-cyan group-hover:w-full transition-all duration-300"></span>
            <span class="absolute top-0 left-1/2 -translate-x-1/2 w-0 h-px bg-sci-cyan group-hover:w-full transition-all duration-300 delay-75"></span>
          </a>
        </div>

        <!-- CTA Button -->
        <div class="hidden md:block">
          <a
            href="#contact"
            class="relative px-6 py-2 text-sm font-orbitron font-medium text-sci-bg bg-sci-cyan hover:bg-sci-cyan/90 transition-all duration-300 clip-corner"
          >
            启动系统
          </a>
        </div>

        <!-- Mobile Menu Button -->
        <button
          @click="isMobileMenuOpen = !isMobileMenuOpen"
          class="md:hidden relative w-8 h-8 flex flex-col justify-center items-center gap-1.5"
        >
          <span
            :class="[
              'w-6 h-0.5 bg-sci-cyan transition-all duration-300',
              isMobileMenuOpen ? 'rotate-45 translate-y-2' : ''
            ]"
          ></span>
          <span
            :class="[
              'w-6 h-0.5 bg-sci-cyan transition-all duration-300',
              isMobileMenuOpen ? 'opacity-0' : ''
            ]"
          ></span>
          <span
            :class="[
              'w-6 h-0.5 bg-sci-cyan transition-all duration-300',
              isMobileMenuOpen ? '-rotate-45 -translate-y-2' : ''
            ]"
          ></span>
        </button>
      </div>
    </div>

    <!-- Mobile Menu -->
    <div
      :class="[
        'md:hidden overflow-hidden transition-all duration-500 bg-sci-bg-light/95 backdrop-blur-md border-b border-sci-border',
        isMobileMenuOpen ? 'max-h-96 opacity-100' : 'max-h-0 opacity-0'
      ]"
    >
      <div class="px-4 py-4 space-y-2">
        <a
          v-for="item in navItems"
          :key="item.href"
          :href="item.href"
          @click="isMobileMenuOpen = false"
          class="block px-4 py-3 text-sci-text-dim hover:text-sci-cyan hover:bg-sci-cyan-dim rounded transition-all duration-300 font-rajdhani"
        >
          {{ item.label }}
        </a>
      </div>
    </div>
  </nav>
</template>

<style scoped>
.clip-corner {
  clip-path: polygon(10% 0, 100% 0, 100% 70%, 90% 100%, 0 100%, 0 30%);
}
</style>
