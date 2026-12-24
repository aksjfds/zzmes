<template>
  <div class="field-grid"><slot /></div>
</template>

<style scoped>
.field-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 16px;
  align-items: start;
}
.field-grid + .field-grid { margin-top: 16px; }
.field-grid :deep(.el-form-item) { grid-column: span 3; min-width: 0; margin-bottom: 0; }
/* 只计表单项，忽略订单数量说明等整行内容。奇数时末三项并排。 */
.field-grid:has(> :nth-last-child(1 of .el-form-item):nth-child(2n+3 of .el-form-item))
  :deep(.el-form-item:nth-last-child(-n+3 of .el-form-item)) { grid-column: span 2; }
.field-grid :deep(.el-form-item:only-child) { grid-column: 1 / -1; }
.field-grid :deep(.el-form-item.is-error) { margin-bottom: 16px; }
.field-grid :deep(.el-form-item__label) { margin-bottom: 6px; font-weight: 500; }
.field-grid :deep(.el-select),
.field-grid :deep(.el-input-number),
.field-grid :deep(.el-autocomplete),
.field-grid :deep(.el-date-editor) { width: 100%; min-width: 0; }
@container (max-width: 580px) {
  .field-grid { gap: 12px 8px; }
  .field-grid :deep(.el-input-number__increase),
  .field-grid :deep(.el-input-number__decrease) { width: 20px; }
  .field-grid :deep(.el-input-number:not(.is-without-controls) .el-input__wrapper) { padding-inline: 21px; }
}
</style>
