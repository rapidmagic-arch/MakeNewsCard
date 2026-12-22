"""호환 경로: 기사 검토는 review, 편집은 edit로 이동했다."""
from meditip.review.review import (bulk_industry, group_proposal, import_ai,
    industry_proposal, prepare, proposal_for, refresh_rule_proposal,
    repair_medicaltimes_metadata, rule_score)
from meditip.edit.edit import set_top_order, update_decision
