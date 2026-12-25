<script setup lang="ts">
import { ref } from 'vue'
import { ElTabPane, ElTabs } from 'element-plus'
import AppIcon from '@/shared/icons/AppIcon.vue'
import { readBlueprint } from './blueprint'

const sources = import.meta.glob<string>('./blueprint.md', { eager: true, query: '?raw', import: 'default' })
const blueprint = readBlueprint(sources['./blueprint.md'] ?? '')
const selectedSection = ref(blueprint.sections[0]?.kind)
const yuan = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY', maximumFractionDigits: 2 })

function priceText(value?: string) {
  if (!value) return '—'
  const amount = value.replace(/[,，¥￥]/gu, '').trim()
  return /^\d+(\.\d+)?$/u.test(amount) ? yuan.format(Number(amount)) : value
}
</script>

<template>
  <main class="blueprint-page erp-page-main">
    <RouterLink to="/" class="blueprint-back"><AppIcon name="arrow" />返回首页</RouterLink>
    <header class="blueprint-hero erp-surface card-motion">
      <div class="hero-icon" aria-hidden="true"><AppIcon name="plans" /></div>
      <div class="hero-copy">
        <h1>{{ blueprint.title || 'ZZMES 上线蓝图计划' }}</h1>
        <p v-if="blueprint.note">{{ blueprint.note }}</p>
      </div>
    </header>

    <ElTabs v-if="blueprint.sections.length" v-model="selectedSection" class="blueprint-tabs" stretch>
      <ElTabPane v-for="section in blueprint.sections" :key="section.kind" :name="section.kind" lazy>
        <template #label>
          <span class="tab-label">{{ section.name }}</span>
          <span class="tab-count">{{ section.items.length }}</span>
        </template>

        <div v-if="section.kind === 'equipment'" class="budget-card erp-surface card-motion">
          <div>
            <h2>设备预算</h2>
            <p v-if="section.note">{{ section.note }}</p>
          </div>
          <strong>{{ priceText(section.budget) }}</strong>
        </div>
        <p v-else-if="section.note" class="section-note">{{ section.note }}</p>

        <ul v-if="section.kind === 'requirements' || section.kind === 'equipment'" class="blueprint-list" role="list">
          <li v-for="(item, index) in section.items" :key="index" class="blueprint-item erp-surface card-motion">
            <div class="item-copy">
              <h2>{{ item.title }}</h2>
              <p v-if="item.content">{{ item.content }}</p>
            </div>
            <dl class="blueprint-fields row-fields">
              <div><dt>责任人</dt><dd>{{ item.owner || '—' }}</dd></div>
              <div v-if="section.kind === 'requirements'"><dt>时间</dt><dd>{{ item.time || '—' }}</dd></div>
              <template v-else>
                <div><dt>数量</dt><dd class="equipment-value">{{ item.quantity || '—' }}</dd></div>
                <div><dt>单价</dt><dd class="equipment-value">{{ priceText(item.price) }}</dd></div>
              </template>
            </dl>
          </li>
        </ul>

        <ol v-else class="blueprint-steps" :class="{ 'launch-steps': section.kind === 'launch' }">
          <li v-for="(item, index) in section.items" :key="index">
            <span v-if="section.kind === 'launch'" class="step-number" aria-hidden="true">{{ index + 1 }}</span>
            <details :open="index === 0" class="step-card erp-surface card-motion">
              <summary>
                <span>{{ item.title }}</span>
                <AppIcon name="arrow" class="step-chevron" />
              </summary>
              <div class="step-body">
                <div class="step-detail"><h2>操作过程</h2><p>{{ item.operation }}</p></div>
                <div class="step-detail acceptance"><h2>验收标准</h2><p>{{ item.acceptance }}</p></div>
                <dl class="blueprint-fields item-footer">
                  <div><dt>责任人</dt><dd>{{ item.owner || '—' }}</dd></div>
                  <div><dt>时间</dt><dd>{{ item.time || '—' }}</dd></div>
                </dl>
              </div>
            </details>
          </li>
        </ol>
      </ElTabPane>
    </ElTabs>
    <p v-else class="section-note" role="status">暂无上线蓝图内容。</p>
  </main>
</template>

<style scoped>
.blueprint-page { width: 100%; max-width: 1320px; margin-inline: auto; }
.blueprint-back { display: inline-flex; align-items: center; gap: 6px; min-height: 44px; margin-bottom: 8px; font-size: 14px; font-weight: 600; }
.blueprint-back :deep(svg) { width: 16px; height: 16px; transform: rotate(180deg); }
.blueprint-back:hover, .blueprint-back:focus-visible { text-decoration: underline; text-underline-offset: 4px; }
.blueprint-hero {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  gap: 20px;
  padding: clamp(24px, 4vw, 48px);
  margin: 0 0 24px;
  overflow: hidden;
  border-color: color-mix(in srgb, var(--erp-primary) 13%, var(--erp-border));
  background: linear-gradient(110deg, var(--erp-surface) 32%, var(--erp-primary-soft));
}
.blueprint-hero::after {
  position: absolute;
  z-index: -1;
  inset: 0 0 0 45%;
  background-image: radial-gradient(var(--erp-primary) 1px, transparent 1px);
  background-size: 16px 16px;
  opacity: .12;
  mask-image: linear-gradient(90deg, transparent, black);
  content: '';
}
.hero-icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: var(--erp-radius-lg);
  background: var(--erp-primary);
  color: var(--erp-on-primary);
  box-shadow: var(--erp-shadow-md);
}
.hero-icon :deep(svg) { width: 32px; height: 32px; }
.hero-copy { min-width: 0; }
.hero-copy h1 { margin: 0; font-size: clamp(26px, 3.6vw, 42px); line-height: 1.25; overflow-wrap: anywhere; }
.hero-copy p { margin: 8px 0 0; color: var(--erp-text-secondary); font-size: 14px; }
.blueprint-tabs :deep(.el-tabs__header) {
  margin-bottom: 20px;
  padding: 6px;
  border: 1px solid var(--erp-border);
  border-radius: var(--erp-radius-lg);
  background: var(--erp-surface);
}
.blueprint-tabs :deep(.el-tabs__nav-wrap) { margin-bottom: 0; }
.blueprint-tabs :deep(.el-tabs__nav) { gap: 4px; padding-block: 1px; }
.blueprint-tabs :deep(.el-tabs__nav-wrap::after),
.blueprint-tabs :deep(.el-tabs__active-bar) { display: none; }
.blueprint-tabs :deep(.el-tabs__nav .el-tabs__item) { gap: 8px; min-height: 44px; padding-inline: 12px; border-radius: var(--erp-radius); }
.blueprint-tabs :deep(.el-tabs__item:hover:not(.is-active)) { background: var(--erp-surface-sunken); }
.blueprint-tabs :deep(.el-tabs__item.is-active) { background: var(--erp-primary-soft); }
.tab-label { white-space: nowrap; }
.tab-count {
  padding: 0 7px;
  border-radius: 12px;
  background: var(--erp-surface-sunken);
  color: var(--erp-text-secondary);
  font-size: 12px;
  line-height: 20px;
  font-variant-numeric: tabular-nums;
}
.blueprint-tabs :deep(.is-active) .tab-count { background: var(--erp-surface); color: var(--erp-primary); }
.section-note { margin: 0 0 16px; color: var(--erp-text-secondary); font-size: 14px; }
.blueprint-list { display: grid; gap: 12px; margin: 0; padding: 0; list-style: none; }
.blueprint-item { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 12px 24px; min-width: 0; padding: 16px 20px; }
.item-copy { min-width: 0; overflow-wrap: anywhere; }
.blueprint-item h2, .budget-card h2 { margin: 0; color: var(--erp-text); font-size: 17px; line-height: 1.5; }
.blueprint-item p, .budget-card p, .step-detail p { margin: 8px 0 0; color: var(--erp-text-secondary); font-size: 14px; overflow-wrap: anywhere; }
.blueprint-fields { display: flex; flex-wrap: wrap; gap: 8px 24px; margin: 0; }
.blueprint-fields > div { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 7px; min-width: 0; }
.blueprint-fields dt { color: var(--erp-text-muted); font-size: 12px; }
.blueprint-fields dd { margin: 0; color: var(--erp-text-secondary); font-size: 13px; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.row-fields { justify-content: flex-end; }
.blueprint-fields .equipment-value { color: var(--erp-text); font-size: 15px; font-weight: 650; }
.budget-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 24px;
  margin-bottom: 16px;
  padding: 22px;
  background: var(--erp-primary-soft);
}
.budget-card strong { color: var(--erp-primary-strong); font-size: clamp(24px, 4vw, 38px); font-variant-numeric: tabular-nums; }
.blueprint-steps { display: grid; gap: 12px; list-style: none; margin: 0; padding: 0; }
.blueprint-steps > li { min-width: 0; }
.launch-steps > li { position: relative; display: grid; grid-template-columns: 34px minmax(0, 1fr); gap: 12px; }
.launch-steps > li:not(:last-child)::before { position: absolute; inset: 24px auto -16px 16px; width: 1px; background: var(--erp-border-strong); content: ''; }
.step-number {
  z-index: 1;
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  margin-top: 10px;
  border: 1px solid var(--erp-border);
  border-radius: 50%;
  background: var(--erp-primary-soft);
  color: var(--erp-primary);
  font-size: 13px;
  font-weight: 650;
}
.step-card summary { display: flex; align-items: center; justify-content: space-between; gap: 12px; min-height: 54px; padding: 12px 18px; font-weight: 650; cursor: pointer; list-style: none; }
.step-card summary::-webkit-details-marker { display: none; }
.step-card summary:focus-visible { color: var(--erp-primary); text-decoration: underline; text-underline-offset: 4px; }
.step-chevron { color: var(--erp-text-muted); transition: transform var(--erp-motion-control) ease-out; }
.step-card[open] .step-chevron { transform: rotate(90deg); }
.step-body { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; padding: 0 18px 16px; }
.step-detail { min-width: 0; padding: 14px; border-radius: var(--erp-radius); background: var(--erp-surface-sunken); }
.step-detail h2 { margin: 0; color: var(--erp-text); font-size: 14px; }
.step-detail.acceptance { background: var(--erp-success-soft); }
.acceptance h2 { color: var(--erp-success-strong); }
.step-body .item-footer { grid-column: 1 / -1; }

@media (max-width: 620px) {
  .blueprint-hero { gap: 12px; padding: 20px 16px; }
  .hero-icon { width: 44px; height: 44px; }
  .hero-icon :deep(svg) { width: 24px; height: 24px; }
  .tab-count { display: none; }
  .blueprint-item { grid-template-columns: minmax(0, 1fr); }
  .row-fields { justify-content: flex-start; }
  .step-body { grid-template-columns: 1fr; }
}
@media (prefers-reduced-motion: reduce) { .step-chevron { transition: none; } }
</style>
