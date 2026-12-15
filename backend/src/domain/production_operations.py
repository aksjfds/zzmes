DEPARTMENT_NAMES = {
    "stamp": "冲压部", "machining": "机加部", "polishing": "表面处理部",
    "assembly": "组装部", "qc": "品质部", "outsource": "委外部",
    "purchase": "外购部", "warehouse": "仓库部",
}

QC_NODES = frozenset({"OP-QC-IQC", "OP-QC-IPQC", "OP-QC-FQC", "OP-QC-OQC", "OP-QC-LINE"})
ENTRY_NODES = frozenset({"OP-WAREHOUSE", "OP-FINISHED"})
ASSEMBLY_NODES = frozenset({"OP-LASER", "OP-ASSEMBLY"})
