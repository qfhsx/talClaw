<script setup lang="ts">
import { ref } from 'vue'

const formData = ref({
  name: '',
  email: '',
  message: '',
})

const isSubmitting = ref(false)
const isSubmitted = ref(false)

const handleSubmit = async () => {
  isSubmitting.value = true
  await new Promise(resolve => setTimeout(resolve, 1500))
  isSubmitting.value = false
  isSubmitted.value = true
  formData.value = { name: '', email: '', message: '' }
  setTimeout(() => { isSubmitted.value = false }, 3000)
}
</script>

<template>
  <section id="contact" class="relative py-24 sm:py-32">
    <div class="absolute inset-0 sci-hex-bg opacity-30" />

    <div class="relative max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
      <!-- Section Header -->
      <div class="text-center mb-16">
        <div class="inline-flex items-center gap-2 px-3 py-1 mb-4 sci-border">
          <span class="text-xs font-orbitron text-sci-cyan tracking-widest">CONTACT</span>
        </div>
        <h2 class="font-orbitron text-3xl sm:text-5xl font-bold mb-4">
          <span class="text-sci-cyan">建立</span>
          <span class="sci-gradient-text">连接</span>
        </h2>
        <p class="text-sci-text-dim max-w-xl mx-auto font-rajdhani text-lg">
          准备好进入未来了吗？留下你的信息，我们将与你建立量子链接
        </p>
      </div>

      <!-- Form -->
      <div class="sci-border bg-sci-bg-card/50 backdrop-blur-sm p-8 sm:p-12 relative">
        <!-- Corner decorations -->
        <div class="absolute top-0 left-0 w-12 h-12 border-t-2 border-l-2 border-sci-cyan" />
        <div class="absolute bottom-0 right-0 w-12 h-12 border-b-2 border-r-2 border-sci-cyan" />

        <form @submit.prevent="handleSubmit" class="space-y-6">
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-6">
            <div class="relative">
              <label class="block text-xs font-orbitron text-sci-cyan tracking-widest mb-2">
                IDENTIFIER
              </label>
              <input
                v-model="formData.name"
                type="text"
                required
                placeholder="输入你的代号"
                class="w-full px-4 py-3 bg-sci-bg-light border border-sci-border text-sci-text font-rajdhani placeholder-sci-text-dim/50 focus:border-sci-cyan focus:outline-none focus:ring-1 focus:ring-sci-cyan/30 transition-all duration-300"
              />
            </div>
            <div class="relative">
              <label class="block text-xs font-orbitron text-sci-cyan tracking-widest mb-2">
                FREQUENCY
              </label>
              <input
                v-model="formData.email"
                type="email"
                required
                placeholder="your@signal.com"
                class="w-full px-4 py-3 bg-sci-bg-light border border-sci-border text-sci-text font-rajdhani placeholder-sci-text-dim/50 focus:border-sci-cyan focus:outline-none focus:ring-1 focus:ring-sci-cyan/30 transition-all duration-300"
              />
            </div>
          </div>

          <div class="relative">
            <label class="block text-xs font-orbitron text-sci-cyan tracking-widest mb-2">
              TRANSMISSION
            </label>
            <textarea
              v-model="formData.message"
              required
              rows="5"
              placeholder="输入你的传输信息..."
              class="w-full px-4 py-3 bg-sci-bg-light border border-sci-border text-sci-text font-rajdhani placeholder-sci-text-dim/50 focus:border-sci-cyan focus:outline-none focus:ring-1 focus:ring-sci-cyan/30 transition-all duration-300 resize-none"
            />
          </div>

          <div class="flex items-center justify-between">
            <div class="flex items-center gap-2 text-xs font-orbitron text-sci-text-dim">
              <span class="w-2 h-2 bg-sci-green rounded-full animate-pulse" />
              <span>ENCRYPTED CHANNEL</span>
            </div>

            <button
              type="submit"
              :disabled="isSubmitting"
              class="relative px-8 py-4 font-orbitron font-bold text-sci-bg bg-sci-cyan hover:bg-sci-cyan/90 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-300 clip-corner overflow-hidden group"
            >
              <span v-if="!isSubmitting && !isSubmitted" class="relative z-10">
                发送信号
              </span>
              <span v-else-if="isSubmitting" class="relative z-10 flex items-center gap-2">
                <span class="w-4 h-4 border-2 border-sci-bg border-t-transparent rounded-full animate-spin" />
                传输中...
              </span>
              <span v-else class="relative z-10 text-sci-green">
                传输完成
              </span>
              <div v-if="!isSubmitting && !isSubmitted" class="absolute inset-0 bg-white/20 translate-x-[-100%] group-hover:translate-x-[100%] transition-transform duration-500" />
            </button>
          </div>
        </form>
      </div>
    </div>
  </section>
</template>

<style scoped>
.clip-corner {
  clip-path: polygon(10% 0, 100% 0, 100% 70%, 90% 100%, 0 100%, 0 30%);
}
</style>
