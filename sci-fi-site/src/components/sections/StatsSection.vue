<script setup lang="ts">
import { ref, onMounted } from 'vue'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'

gsap.registerPlugin(ScrollTrigger)

const stats = [
  { value: 99.9, suffix: '%', label: '系统稳定性', subtitle: 'UPTIME' },
  { value: 2.4, suffix: 'B', label: '数据处理量', subtitle: 'DATA/DAY' },
  { value: 150, suffix: '+', label: '合作国家', subtitle: 'COUNTRIES' },
  { value: 10000, suffix: '+', label: '科研人员', subtitle: 'SCIENTISTS' },
]

const sectionRef = ref<HTMLElement | null>(null)
const countersRef = ref<HTMLElement[]>([])

onMounted(() => {
  if (!sectionRef.value) return

  countersRef.value.forEach((counter, index) => {
    const stat = stats[index]!
    const obj = { value: 0 }

    gsap.to(obj, {
      value: stat.value,
      duration: 2,
      ease: 'power2.out',
      scrollTrigger: {
        trigger: counter,
        start: 'top 80%',
        toggleActions: 'play none none none',
      },
      onUpdate: () => {
        if (stat.value >= 1000) {
          counter.textContent = Math.floor(obj.value).toLocaleString()
        } else {
          counter.textContent = obj.value.toFixed(stat.value % 1 !== 0 ? 1 : 0)
        }
      },
    })
  })
})
</script>

<template>
  <section id="stats" ref="sectionRef" class="relative py-24 sm:py-32 overflow-hidden">
    <!-- Background effects -->
    <div class="absolute inset-0 bg-gradient-to-b from-sci-bg via-sci-bg-light to-sci-bg" />
    <div class="absolute inset-0 sci-grid-bg opacity-10" />

    <div class="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <!-- Section Header -->
      <div class="text-center mb-16">
        <div class="inline-flex items-center gap-2 px-3 py-1 mb-4 sci-border">
          <span class="text-xs font-orbitron text-sci-cyan tracking-widest">METRICS</span>
        </div>
        <h2 class="font-orbitron text-3xl sm:text-5xl font-bold mb-4">
          <span class="text-sci-cyan">核心</span>
          <span class="sci-gradient-text">数据</span>
        </h2>
      </div>

      <!-- Stats Grid -->
      <div class="grid grid-cols-2 lg:grid-cols-4 gap-6">
        <div
          v-for="(stat, index) in stats"
          :key="stat.label"
          class="relative group p-6 sm:p-8 sci-border bg-sci-bg-card/30 backdrop-blur-sm text-center hover:border-sci-cyan/40 transition-all duration-500"
        >
          <!-- Corner accents -->
          <div class="absolute top-0 left-0 w-6 h-6 border-t border-l border-sci-cyan/30" />
          <div class="absolute bottom-0 right-0 w-6 h-6 border-b border-r border-sci-cyan/30" />

          <!-- Value -->
          <div class="mb-2">
            <span
              ref="countersRef"
              class="font-orbitron text-4xl sm:text-5xl font-black text-sci-cyan text-glow-cyan"
            >
              0
            </span>
            <span class="font-orbitron text-2xl sm:text-3xl font-bold text-sci-cyan">{{ stat.suffix }}</span>
          </div>

          <!-- Label -->
          <div class="text-sci-text font-rajdhani font-semibold text-sm sm:text-base">{{ stat.label }}</div>
          <div class="text-xs font-orbitron text-sci-text-dim tracking-widest mt-1">{{ stat.subtitle }}</div>

          <!-- Hover effect -->
          <div class="absolute inset-0 bg-sci-cyan-dim opacity-0 group-hover:opacity-10 transition-opacity duration-500 pointer-events-none" />
        </div>
      </div>
    </div>
  </section>
</template>
