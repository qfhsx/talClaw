<script setup lang="ts">
import { ref, onMounted } from 'vue'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'

gsap.registerPlugin(ScrollTrigger)

const features = [
  {
    icon: 'M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z',
    title: '量子计算',
    subtitle: 'QUANTUM',
    description: '利用量子叠加态进行并行计算，突破传统计算机的物理极限，实现指数级性能提升。',
    color: 'cyan',
  },
  {
    icon: 'M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5',
    title: '神经接口',
    subtitle: 'NEURAL',
    description: '直接连接人脑与数字世界，实现思维与机器的无缝交互，开启意识上传的新纪元。',
    color: 'purple',
  },
  {
    icon: 'M21 12a9 9 0 01-9 9m9-9a9 9 0 00-9-9m9 9H3m9 9a9 9 0 01-9-9m9 9c1.657 0 3-4.03 3-9s-1.343-9-3-9m0 18c-1.657 0-3-4.03-3-9s1.343-9 3-9m-9 9a9 9 0 019-9',
    title: '全息投影',
    subtitle: 'HOLOGRAM',
    description: '无需佩戴任何设备即可体验沉浸式三维空间，重新定义远程协作与娱乐体验。',
    color: 'green',
  },
  {
    icon: 'M9 3v2m6-2v2M9 19v2m6-2v2M5 9H3m2 6H3m18-6h-2m2 6h-2M7 19h10a2 2 0 002-2V7a2 2 0 00-2-2H7a2 2 0 00-2 2v10a2 2 0 002 2zM9 9h6v6H9V9z',
    title: 'AI 核心',
    subtitle: 'AI CORE',
    description: '具备自我进化能力的通用人工智能，能够理解、学习和创造，成为人类的终极伙伴。',
    color: 'orange',
  },
]

const sectionRef = ref<HTMLElement | null>(null)
const cardsRef = ref<HTMLElement[]>([])

onMounted(() => {
  if (!sectionRef.value) return

  const cards = cardsRef.value
  cards.forEach((card, index) => {
    gsap.fromTo(
      card,
      { opacity: 0, y: 60, scale: 0.95 },
      {
        opacity: 1,
        y: 0,
        scale: 1,
        duration: 0.8,
        delay: index * 0.15,
        ease: 'power3.out',
        scrollTrigger: {
          trigger: card,
          start: 'top 85%',
          toggleActions: 'play none none none',
        },
      }
    )
  })
})
</script>

<template>
  <section id="features" ref="sectionRef" class="relative py-24 sm:py-32 sci-hex-bg">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <!-- Section Header -->
      <div class="text-center mb-16">
        <div class="inline-flex items-center gap-2 px-3 py-1 mb-4 sci-border">
          <span class="text-xs font-orbitron text-sci-cyan tracking-widest">TECHNOLOGIES</span>
        </div>
        <h2 class="font-orbitron text-3xl sm:text-5xl font-bold mb-4">
          <span class="text-sci-cyan">核心</span>
          <span class="sci-gradient-text">技术</span>
        </h2>
        <p class="text-sci-text-dim max-w-xl mx-auto font-rajdhani text-lg">
          四大前沿技术支柱，构建未来世界的基石
        </p>
      </div>

      <!-- Features Grid -->
      <div class="grid grid-cols-1 md:grid-cols-2 gap-6 lg:gap-8">
        <div
          v-for="(feature, index) in features"
          :key="feature.title"
          ref="cardsRef"
          class="group relative p-6 sm:p-8 sci-border bg-sci-bg-card/50 backdrop-blur-sm hover:border-sci-cyan/50 transition-all duration-500 overflow-hidden"
        >
          <!-- Hover glow -->
          <div
            :class="[
              'absolute -top-20 -right-20 w-40 h-40 rounded-full blur-3xl opacity-0 group-hover:opacity-30 transition-opacity duration-500',
              feature.color === 'cyan' ? 'bg-sci-cyan' :
              feature.color === 'purple' ? 'bg-sci-purple' :
              feature.color === 'green' ? 'bg-sci-green' : 'bg-sci-orange'
            ]"
          />

          <!-- Corner accent -->
          <div
            :class="[
              'absolute top-0 left-0 w-8 h-8 border-t-2 border-l-2',
              feature.color === 'cyan' ? 'border-sci-cyan' :
              feature.color === 'purple' ? 'border-sci-purple' :
              feature.color === 'green' ? 'border-sci-green' : 'border-sci-orange'
            ]"
          />

          <!-- Icon -->
          <div class="relative mb-6">
            <div
              :class="[
                'w-14 h-14 flex items-center justify-center border sci-border-l',
                feature.color === 'cyan' ? 'text-sci-cyan border-sci-cyan/30 bg-sci-cyan-dim' :
                feature.color === 'purple' ? 'text-sci-purple border-sci-purple/30 bg-sci-purple-dim' :
                feature.color === 'green' ? 'text-sci-green border-sci-green/30 bg-sci-green-dim' : 'text-sci-orange border-sci-orange/30 bg-sci-orange/10'
              ]"
            >
              <svg class="w-7 h-7" fill="none" stroke="currentColor" viewBox="0 0 24 24" stroke-width="1.5">
                <path stroke-linecap="round" stroke-linejoin="round" :d="feature.icon" />
              </svg>
            </div>
          </div>

          <!-- Content -->
          <div class="relative">
            <span
              :class="[
                'text-xs font-orbitron tracking-widest mb-1 block',
                feature.color === 'cyan' ? 'text-sci-cyan' :
                feature.color === 'purple' ? 'text-sci-purple' :
                feature.color === 'green' ? 'text-sci-green' : 'text-sci-orange'
              ]"
            >
              {{ feature.subtitle }}
            </span>
            <h3 class="font-orbitron text-xl font-bold text-sci-text mb-3 group-hover:text-sci-cyan transition-colors">
              {{ feature.title }}
            </h3>
            <p class="text-sci-text-dim font-rajdhani leading-relaxed">
              {{ feature.description }}
            </p>
          </div>

          <!-- Index number -->
          <div class="absolute bottom-4 right-4 font-orbitron text-5xl font-black opacity-5 group-hover:opacity-10 transition-opacity">
            0{{ index + 1 }}
          </div>

          <!-- Bottom line animation -->
          <div class="absolute bottom-0 left-0 h-0.5 w-0 group-hover:w-full transition-all duration-700"
            :class="[
              feature.color === 'cyan' ? 'bg-sci-cyan' :
              feature.color === 'purple' ? 'bg-sci-purple' :
              feature.color === 'green' ? 'bg-sci-green' : 'bg-sci-orange'
            ]"
          />
        </div>
      </div>
    </div>
  </section>
</template>
