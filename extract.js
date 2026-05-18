// Extract all sent emails from HotHawk
// Run this in the browser console while on app.hothawk.ai
(async () => {
  const WORKSPACE_ID = "0e57d4e1-412b-4c4d-8796-042fb43affbe";
  const API_BASE = "https://api.hothawk.ai";
  const PAGE_SIZE = 100;

  const allEmails = [];
  let page = 1;
  let hasMore = true;

  console.log("Starting extraction... This will take a while for 73k+ emails");

  while (hasMore) {
    const url = `${API_BASE}/threads?page=${page}&take=${PAGE_SIZE}&workspaceId=${WORKSPACE_ID}&folder=SENT&isClient=false`;

    try {
      const res = await fetch(url, { credentials: 'include' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();

      if (!data.data || data.data.length === 0) {
        hasMore = false;
        break;
      }

      // Flatten immediately to save memory
      for (const thread of data.data) {
        const to = thread.to?.[0] || {};
        allEmails.push({
          id: thread.id,
          thread_id: thread.threadId,
          from_name: thread.fromName,
          from_email: thread.fromEmail,
          to_name: to.name || '',
          to_email: to.address || '',
          subject: thread.subject,
          sent_date: thread.lastSentDate || thread.date,
          created_at: thread.createdAt,
          account_id: thread.accountId,
          contact_id: thread.contactId || '',
          sequence_id: thread.sequenceId || '',
          labels: (thread.labels || []).join(','),
        });
      }

      if (page % 10 === 0 || page === 1) {
        console.log(`Page ${page}: ${allEmails.length} emails collected`);
      }

      page++;

      // Shorter delay since we're fetching a lot of data
      await new Promise(r => setTimeout(r, 50));
    } catch (e) {
      console.error(`Error on page ${page}:`, e.message);
      hasMore = false;
    }
  }

  console.log(`\n✅ Extraction complete! Total emails: ${allEmails.length}`);
  console.log('Data is in window.__extractedEmails');

  window.__extractedEmails = allEmails;

  // Return summary
  return {
    count: allEmails.length,
    sample: allEmails.slice(0, 3),
    message: "Data extracted. Access via window.__extractedEmails"
  };
})();
