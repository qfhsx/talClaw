<script setup lang="ts">
import SciFiNav from './components/SciFiNav.vue'
import HeroSection from './components/sections/HeroSection.vue'
import FeaturesSection from './components/sections/FeaturesSection.vue'
import TimelineSection from './components/sections/TimelineSection.vue'
import StatsSection from './components/sections/StatsSection.vue'
import ContactSection from './components/sections/ContactSection.vue'
import SciFiFooter from './components/SciFiFooter.vue'
</script>

<template>
  <div class="min-h-screen bg-sci-bg text-sci-text overflow-x-hidden">
    <SciFiNav />
    <main>
      <HeroSection />
      <FeaturesSection />
      <TimelineSection />
      <StatsSection />
      <ContactSection />
    </main>
    <SciFiFooter />
  </div>
</template>

<style>
html {
  scroll-behavior: smooth;
}
</style>
