let collectionRunning=false, collectionWasActive=false, pollBusy=false, collectionError='', collectionSubmitting=false;
let sourceCatalog=new Map();
let lastApprovalMarker='',approvalSummaryText='',approvalSummaryMarker='';
let completedCollectionMarker=null;
let collectionGeneration=0;
