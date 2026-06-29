<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'

const canvasRef = ref<HTMLCanvasElement | null>(null)
let animationId: number

onMounted(() => {
  const canvas = canvasRef.value
  if (!canvas) return

  const ctx = canvas.getContext('2d')
  if (!ctx) return

  const resize = () => {
    canvas.width = window.innerWidth
    canvas.height = window.innerHeight
  }
  resize()
  window.addEventListener('resize', resize)

  // Star field
  const stars: { x: number; y: number; z: number; size: number }[] = []
  const starCount = 400

  for (let i = 0; i < starCount; i++) {
    stars.push({
      x: (Math.random() - 0.5) * canvas.width * 2,
      y: (Math.random() - 0.5) * canvas.height * 2,
      z: Math.random() * 1000,
      size: Math.random() * 2 + 0.5,
    })
  }

  let speed = 0.5

  const animate = () => {
    ctx.fillStyle = 'rgba(5, 5, 8, 0.2)'
    ctx.fillRect(0, 0, canvas.width, canvas.height)

    const cx = canvas.width / 2
    const cy = canvas.height / 2

    stars.forEach((star) => {
      star.z -= speed
      if (star.z <= 0) {
        star.z = 1000
        star.x = (Math.random() - 0.5) * canvas.width * 2
        star.y = (Math.random() - 0.5) * canvas.height * 2
      }

      const sx = (star.x / star.z) * 500 + cx
      const sy = (star.y / star.z) * 500 + cy
      const size = (1 - star.z / 1000) * star.size * 3
      const alpha = 1 - star.z / 1000

      if (sx > 0 && sx < canvas.width && sy > 0 && sy < canvas.height) {
        ctx.beginPath()
        ctx.arc(sx, sy, size, 0, Math.PI * 2)
        ctx.fillStyle = `rgba(0, 240, 255, ${alpha})`
        ctx.fill()

        // Trail effect
        if (size > 1) {
          const px = (star.x / (star.z + speed * 10)) * 500 + cx
          const py = (star.y / (star.z + speed * 10)) * 500 + cy
          ctx.beginPath()
          ctx.moveTo(sx, sy)
          ctx.lineTo(px, py)
          ctx.strokeStyle = `rgba(0, 240, 255, ${alpha * 0.3})`
          ctx.lineWidth = size * 0.5
          ctx.stroke()
        }
      }
    })

    animationId = requestAnimationFrame(animate)
  }

  animate()

  onUnmounted(() => {
    window.removeEventListener('resize', resize)
    cancelAnimationFrame(animationId)
  })
})
</script>

<template>
  <section id="hero" class="relative min-h-screen flex items-center justify-center overflow-hidden">
    <!-- Canvas Starfield -->
    <canvas ref="canvasRef" class="absolute inset-0 z-0"></canvas>

    <!-- Grid overlay -->
    <div class="absolute inset-0 sci-grid-bg opacity-30 z-[1]"></div>

    <!-- Radial gradient overlay -->
    <div class="absolute inset-0 bg-gradient-radial from-sci-cyan-dim via-transparent to-transparent z-[2]"></div>

    <!-- Content -->
    <div class="relative z-10 text-center px-4 max-w-5xl mx-auto">
      <!-- Status badge -->
      <div class="inline-flex items-center gap-2 px-4 py-2 mb-8 sci-border bg-sci-bg-card/50 backdrop-blur-sm">
        <span class="w-2 h-2 bg-sci-green rounded-full animate-pulse"></span>
        <span class="text-xs font-orbitron text-sci-green tracking-widest">SYSTEM ONLINE</span>
      </div>

      <!-- Main title -->
      <h1 class="font-orbitron text-5xl sm:text-7xl lg:text-8xl font-black mb-6 leading-tight">
        <span class="block text-sci-cyan text-glow-cyan">NEXUS</span>
        <span class="block sci-gradient-text mt-2">PROTOCOL</span>
      </h1>

      <!-- Subtitle -->
      <p class="text-lg sm:text-xl text-sci-text-dim max-w-2xl mx-auto mb-4 font-rajdhani leading-relaxed">
        探索人类与人工智能共存的未来边界
        <br class="hidden sm:block" />
        连接现实与数字宇宙的桥梁
      </p>

      <!-- Decorative line -->
      <div class="flex items-center justify-center gap-4 my-8">
        <div class="h-px w-16 bg-gradient-to-r from-transparent to-sci-cyan"></div>
        <div class="w-2 h-2 border border-sci-cyan rotate-45"></div>
        <div class="h-px w-16 bg-gradient-to-l from-transparent to-sci-cyan"></div>
      </div>

      <!-- CTA Buttons -->
      <div class="flex flex-col sm:flex-row items-center justify-center gap-4">
        <a
          href="#features"
          class="group relative px-8 py-4 font-orbitron font-bold text-sci-bg bg-sci-cyan hover:bg-sci-cyan/90 transition-all duration-300 clip-corner"
        >
          <span class="relative z-10">探索技术</span>
          <div class="absolute inset-0 bg-white/20 translate-x-[-100%] group-hover:translate-x-[100%] transition-transform duration-500"></div>
        </a>
        <a
          href="#timeline"
          class="px-8 py-4 font-orbitron font-bold text-sci-cyan border border-sci-cyan hover:bg-sci-cyan-dim transition-all duration-300 clip-corner-reverse"
        >
          查看时间线
        </a>
      </div>

      <!-- Scroll indicator -->
      <div class="absolute bottom-8 left-1/2 -translate-x-1/2 flex flex-col items-center gap-2 animate-bounce">
        <span class="text-xs font-orbitron text-sci-text-dim tracking-widest">SCROLL</span>
        <div class="w-px h-8 bg-gradient-to-b from-sci-cyan to-transparent"></div>
      </div>
    </div>

    <!-- Corner decorations -->
    <div class="absolute top-20 left-8 w-16 h-16 border-l-2 border-t-2 border-sci-cyan/30 z-[3]"></div>
    <div class="absolute top-20 right-8 w-16 h-16 border-r-2 border-t-2 border-sci-cyan/30 z-[3]"></div>
    <div class="absolute bottom-20 left-8 w-16 h-16 border-l-2 border-b-2 border-sci-cyan/30 z-[3]"></div>
    <div class="absolute bottom-20 right-8 w-16 h-16 border-r-2 border-b-2 border-sci-cyan/30 z-[3]"></div>
  </section>
</template>

<style scoped>
.clip-corner {
  clip-path: polygon(10% 0, 100% 0, 100% 70%, 90% 100%, 0 100%, 0 30%);
}
.clip-corner-reverse {
  clip-path: polygon(0 0, 90% 0, 100% 30%, 100% 100%, 10% 100%, 0 70%);
}
.bg-gradient-radial {
  background: radial-gradient(circle at center, var(--tw-gradient-from), var(--tw-gradient-to));
}
</style>
