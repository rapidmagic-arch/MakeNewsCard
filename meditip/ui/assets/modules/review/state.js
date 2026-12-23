/* State of the article review and editing workbench. */
let reviewGroups=[],editingReviewGroupId=null;
let queueKind="recommended",detailItemId=null,detailDirty=false;
const selectedIds=new Set(),cardDrafts=new Map();
let pageIndex=0,cardIndex=0,cardMode=false;
const PAGE_SIZE=12;
