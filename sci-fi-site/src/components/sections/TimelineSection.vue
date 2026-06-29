<script setup lang="ts">
import { ref, onMounted } from 'vue'
import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'

gsap.registerPlugin(ScrollTrigger)

const timeline = [
  {
    year: '2024',
    title: '项目启动',
    subtitle: 'PROJECT INITIATION',
    description: 'NEXUS 协议正式启动，集结全球顶尖科学家与工程师，开启人类与AI协作的新篇章。',
    status: 'completed',
  },
  {
    year: '2026',
    title: '原型验证',
    subtitle: 'PROTOTYPE VALIDATION',
    description: '第一代量子神经接口原型完成实验室验证，成功实现人脑与AI的双向信息传输。',
    status: 'completed',
  },
  {
    year: '2028',
    title: '公测阶段',
    subtitle: 'PUBLIC BETA',
    description: '全息投影系统进入公开测试，首批1000名志愿者体验沉浸式数字世界。',
    status: 'active',
  },
  {
    year: '2030',
    title: '全面部署',
    subtitle: 'FULL DEPLOYMENT',
    description: '四大核心技术完成整合，NEXUS 网络覆盖全球主要城市，开启后人类时代。',
    status: 'upcoming',
  },
  {
    year: '2035',
    title: '星际链接',
    subtitle: 'INTERSTELLAR LINK',
    description: '建立地月量子通信网络，人类意识首次实现跨星球实时传输。',
    status: 'upcoming',
  },
]

const sectionRef = ref<HTMLElement | null>(null)
const itemsRef = ref<HTMLElement[]>([])

onMounted(() => {
  if (!sectionRef.value) return

  itemsRef.value.forEach((item, index) => {
    const isEven = index % 2 === 0
    gsap.fromTo(
      item,
      { opacity: 0, x: isEven ? -60 : 60 },
      {
        opacity: 1,
        x: 0,
        duration: 0.8,
        ease: 'power3.out',
        scrollTrigger: {
          trigger: item,
          start: 'top 80%',
          toggleActions: 'play none none none',
        },
      }
    )
  })
})
</script>

<template>
  <section id="timeline" ref="sectionRef" class="relative py-24 sm:py-32">
    <!-- Background -->
    <div class="absolute inset-0 sci-grid-bg opacity-20"></div>

    <div class="relative max-w-5xl mx-auto px-4 sm:px-6 lg:px-8">
      <!-- Section Header -->
      <div class="text-center mb-20">
        <div class="inline-flex items-center gap-2 px-3 py-1 mb-4 sci-border">
          <span class="text-xs font-orbitron text-sci-cyan tracking-widest">ROADMAP</span>
        </div>
        <h2 class="font-orbitron text-3xl sm:text-5xl font-bold mb-4">
          <span class="text-sci-cyan">发展</span>
          <span class="sci-gradient-text">时间线</span>
        </h2>
        <p class="text-sci-text-dim max-w-xl mx-auto font-rajdhani text-lg">
          从构想到现实，每一步都是人类文明的里程碑
        </p>
      </div>

      <!-- Timeline -->
      <div class="relative">
        <!-- Center line -->
        <div class="absolute left-4 sm:left-1/2 top-0 bottom-0 w-px bg-gradient-to-b from-sci-cyan via-sci-purple to-sci-cyan sm:-translate-x-px"></div>

        <!-- Timeline items -->
        <div class="space-y-12 sm:space-y-16">
          <div
            v-for="(item, index) in timeline"
            :key="item.year"
            ref="itemsRef"
            :class="[
              'relative flex items-start gap-6 sm:gap-0',
              index % 2 === 0 ? 'sm:flex-row' : 'sm:flex-row-reverse'
            ]"
          >
            <!-- Content -->
            <div :class="[
              'flex-1 sm:w-1/2',
              index % 2 === 0 ? 'sm:pr-12 sm:text-right' : 'sm:pl-12'
            ]">
              <div class="sci-border bg-sci-bg-card/50 backdrop-blur-sm p-6 relative group hover:border-sci-cyan/40 transition-all duration-500">
                <!-- Status indicator -->
                <div class="absolute -top-3" :class="index % 2 === 0 ? 'right-6' : 'left-6'">
                  <span
                    :class="[
                      'px-3 py-1 text-xs font-orbitron tracking-wider',
                      item.status === 'completed' ? 'bg-sci-green-dim text-sci-green border border-sci-green/30' :
                      item.status === 'active' ? 'bg-sci-cyan-dim text-sci-cyan border border-sci-cyan/30 animate-pulse' :
                      'bg-sci-purple-dim text-sci-purple border border-sci-purple/30'
                    ]"
                  >
                    {{ item.status === 'completed' ? '已完成' : item.status === 'active' ? '进行中' : '计划中' }}
                  </span>
                </div>

                <span class="text-3xl font-orbitron font-black text-sci-cyan/20 block mb-2">{{ item.year }}</span>
                <h3 class="font-orbitron text-lg font-bold text-sci-text mb-1">{{ item.title }}</h3>
                <span class="text-xs font-orbitron text-sci-cyan tracking-widest block mb-3">{{ item.subtitle }}</span>
                <p class="text-sci-text-dim font-rajdhani text-sm leading-relaxed">{{ item.description }}</p>

                <!-- Hover glow -->
                <div class="absolute inset-0 bg-sci-cyan-dim opacity-0 group-hover:opacity-10 transition-opacity duration-500 pointer-events-none"></div>
              </div>
            </div>

            <!-- Center dot -->
            <div class="absolute left-4 sm:left-1/2 -translate-x-1/2 mt-6 z-10">
              <div :class="[
                'w-4 h-4 rounded-full border-2',
                item.status === 'completed' ? 'bg-sci-green border-sci-green' :
                item.status === 'active' ? 'bg-sci-cyan border-sci-cyan animate-pulse' :
                'bg-sci-bg border-sci-purple'
              ]">
                <div v-if="item.status === 'active'" class="w-full h-full rounded-full bg-sci-cyan animate-ping opacity-50"></div>
              </div>
            </div>

            <!-- Spacer for other side -->
            <div class="hidden sm:block sm:w-1/2"></div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
