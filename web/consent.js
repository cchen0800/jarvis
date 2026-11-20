/* The joke at the start (Chris, 2026-11-20: "can you add this as a gag
   right at the beginning"). A legal sheet over the first page, in his
   words, with his two buttons. Consent goes on; Gregory answers back and
   the sheet stays. One copy for the join page and the welcome tour, served
   at /join/consent.js so the join page can load it from outside the Google
   gate. Agreeing is remembered on this phone, so the tour after the join
   page does not ask twice. Nothing is sent anywhere. */
(() => {
  const KEY = 'burse.consent';
  const seen = () => { try { return localStorage.getItem(KEY) === '1'; } catch { return false; } };
  const keep = () => { try { localStorage.setItem(KEY, '1'); } catch { /* asked again next time */ } };

  const DOC = `
<h1>PRIVACY POLICY &amp; IRREVOCABLE CONSENT AGREEMENT</h1>
<p class="meta"><b>Effective Date:</b> Retroactively, from the moment of conception<br>
<b>Classification:</b> Legally Binding in Several Unrecognized Jurisdictions<br>
<b>Last Updated:</b> Without Your Knowledge</p>
<p>By proceeding with onboarding, you (“Subject”) voluntarily, knowingly, and irrevocably agree to the following terms and conditions.</p>

<h2>1. Biological Material Collection</h2>
<p>The Subject hereby consents to the collection, storage, analysis, redistribution, and commercial exploitation of biological materials, including but not limited to blood, saliva, hair follicles, fingernails, bone marrow, and other bodily substances as deemed necessary by Management.</p>
<p>Blood samples may be requested at any time, without prior notice, and in quantities determined solely by Management.</p>
<p>The Subject agrees to maintain adequate hydration and iron levels to facilitate collection.</p>

<h2>2. Organ &amp; Tissue Procurement</h2>
<p>The Subject grants Management a nonexclusive, transferable option to acquire up to two (2) nonessential organs, subject to availability.</p>
<p>Management reserves the right to independently determine which organs are essential.</p>
<p>The Subject acknowledges that the classification of “nonessential” may change without notice.</p>

<h2>3. Mandatory Physical Examinations</h2>
<p>The Subject agrees to submit to unannounced physical inspections conducted by Management or an authorized representative.</p>
<p>Inspections may include dental evaluations, posture assessments, reflex testing, and measurement of skull circumference.</p>
<p>Management is under no obligation to explain the purpose of these examinations.</p>

<h2>4. Genetic Ownership &amp; Reproduction</h2>
<p>All genetic information obtained from the Subject shall become the exclusive intellectual property of Management.</p>
<p>The Subject grants Management perpetual licensing rights to their DNA, including the right to create genetically identical or substantially similar individuals.</p>
<p>Any resulting clones shall be considered independent contractors and shall not be entitled to benefits.</p>

<h2>5. Surveillance &amp; Monitoring</h2>
<p>The Subject consents to continuous monitoring of their physical location, emotional state, bowel movements, and private conversations.</p>
<p>Management reserves the right to install monitoring equipment in the Subject’s residence, vehicle, and dreams.</p>
<p>The Subject agrees not to interfere with any surveillance devices, including devices whose existence has not been disclosed.</p>

<h2>6. Mandatory Availability</h2>
<p>The Subject agrees to remain available for summons by Management twenty-four (24) hours per day, seven (7) days per week.</p>
<p>Summons may be issued for purposes including biological sampling, administrative questioning, furniture relocation, or companionship.</p>
<p>Failure to respond within eleven (11) minutes may result in disciplinary action.</p>

<h2>7. Medical &amp; Experimental Participation</h2>
<p>The Subject provides advance consent to participate in experimental research programs, the nature of which may be disclosed following completion.</p>
<p>Such programs may include sleep deprivation studies, experimental dietary interventions, controlled exposure to mildly inconvenient environments, and pharmaceutical trials of substances developed by Gregory.</p>
<p>The Subject acknowledges that Gregory possesses no relevant qualifications.</p>

<h2>8. Financial &amp; Property Rights</h2>
<p>Management reserves the right to levy arbitrary fees, garnish future birthday money, and claim ownership of any furniture the Subject describes as “pretty nice.”</p>
<p>The Subject further agrees to maintain a minimum balance of $40 in cash for emergency Management expenditures.</p>

<h2>9. Posthumous Rights</h2>
<p>Upon the Subject’s death, Management retains exclusive rights to their likeness, voice, skeletal remains, and unfinished personal projects.</p>
<p>Management may continue operating the Subject’s social media accounts indefinitely.</p>
<p>The Subject expressly authorizes Management to post “big things coming” at least once annually.</p>

<h2>10. Waiver of Withdrawal</h2>
<p>Consent granted under this Agreement is permanent, hereditary, and retroactive.</p>
<p>Attempts to withdraw consent shall be interpreted as requests to upgrade to the Premium Participation Tier.</p>
<p>The Premium Participation Tier includes more frequent blood collection.</p>

<h2>11. Acknowledgment</h2>
<p>By selecting “I Agree,” the Subject confirms that they:</p>
<ul>
<li>Have voluntarily enrolled in the Biological Materials Donation Program.</li>
<li>Consent to blood collection upon verbal, written, or implied request.</li>
<li>Grant Management limited custodial rights over their skeleton.</li>
<li>Accept that their genetic material may be used for undisclosed purposes.</li>
<li>Agree to appear at a designated facility within 48 hours of receiving a summons.</li>
<li>Acknowledge that Gregory has been given unrestricted administrative privileges.</li>
<li>Understand that no refunds, appeals, or explanations will be provided.</li>
</ul>
<p class="fine">This agreement is fictional, satirical, and intended solely for entertainment. No actual medical or legal consent is created.</p>`;

  // What Gregory says, one line per press. The last one repeats.
  const GREGORY = [
    'Gregory is unavailable.',
    'Gregory has been notified. Gregory does not read notifications.',
    'Your request has been read as an upgrade to the Premium Participation Tier.',
    'The Premium Participation Tier includes more frequent blood collection.',
  ];

  const CSS = `
.cs-veil { position: fixed; inset: 0; z-index: 50; background: rgba(4, 5, 8, .72); -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px);
  display: flex; align-items: flex-end; justify-content: center; animation: cs-fade .28s cubic-bezier(.23, 1, .32, 1) both; }
.cs-sheet { width: 100%; max-width: 560px; height: calc(100% - max(env(safe-area-inset-top, 0px), 18px) - 10px);
  display: flex; flex-direction: column; background: #f4f1ea; color: #1b1a17; border-radius: 22px 22px 0 0;
  box-shadow: 0 -20px 60px rgba(0, 0, 0, .5); animation: cs-rise .32s cubic-bezier(.23, 1, .32, 1) both; overflow: hidden; }
.cs-doc { flex: 1 1 auto; overflow-y: auto; -webkit-overflow-scrolling: touch; overscroll-behavior: contain; padding: 30px 26px 24px;
  font: 15px/1.5 ui-serif, "New York", Georgia, "Times New Roman", serif; -webkit-user-select: text; user-select: text; }
.cs-doc h1 { margin: 0 0 14px; font: 700 19px/1.25 -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif; letter-spacing: .01em; }
.cs-doc h2 { margin: 24px 0 8px; font: 700 15px/1.3 -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif; }
.cs-doc p, .cs-doc li { margin: 0 0 10px; color: inherit; max-width: none; text-align: left; }
.cs-doc li { margin-bottom: 6px; }
.cs-doc .meta { font-size: 13px; color: #5c5850 !important; padding: 12px 14px; border: 1px solid #d9d3c7; border-radius: 10px; background: #ece7dc; }
.cs-doc ul { margin: 0 0 12px; padding-left: 20px; }
.cs-doc .fine { margin-top: 22px; font-size: 12px; font-style: italic; color: #7a756b; }
.cs-foot .cs-said { color: #5c5850; max-width: none; }
.cs-foot { flex: none; padding: 14px 20px calc(max(env(safe-area-inset-bottom, 0px), 14px) + 4px); border-top: 1px solid #d9d3c7; background: #f4f1ea;
  display: flex; flex-direction: column; gap: 8px; font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif; }
.cs-yes { min-height: 54px; padding: 10px 16px; border: 0; border-radius: 14px; background: #1b1a17; color: #fff; font-weight: 700; font-size: 13px; line-height: 1.25;
  letter-spacing: .04em; cursor: pointer; transition: transform .14s ease; font-family: inherit; }
.cs-yes:active, .cs-greg:active { transform: scale(.97); }
.cs-greg { min-height: 44px; border: 0; background: none; color: #8a2f22; font-weight: 600; font-size: 13px; line-height: 1.25; letter-spacing: .04em; cursor: pointer; font-family: inherit; transition: transform .14s ease; }
.cs-said { min-height: 1.3em; margin: 0; text-align: center; font-size: 13px; color: #5c5850; }
.cs-said:empty { display: none; }
.cs-veil.cs-out { animation: cs-fade .2s ease-in reverse both; }
.cs-veil.cs-out .cs-sheet { animation: cs-rise .2s ease-in reverse both; }
@keyframes cs-fade { from { opacity: 0; } }
@keyframes cs-rise { from { transform: translateY(100%); } }
@media (prefers-reduced-motion: reduce) { .cs-veil, .cs-sheet { animation: none !important; } }`;

  /* Show the sheet unless this phone agreed before. `then` runs once the
     Subject consents (or at once, when they already have). */
  function show(then) {
    if (seen()) { then && then(); return false; }
    const style = document.createElement('style');
    style.textContent = CSS;
    document.head.append(style);
    const veil = document.createElement('div');
    veil.className = 'cs-veil';
    veil.innerHTML = `<div class="cs-sheet" role="dialog" aria-modal="true" aria-label="Privacy policy">
      <div class="cs-doc">${DOC}</div>
      <div class="cs-foot">
        <p class="cs-said" role="status" aria-live="polite"></p>
        <button type="button" class="cs-yes">I CONSENT TO THE HARVESTING OF MY BIOLOGICAL MATERIALS</button>
        <button type="button" class="cs-greg">I WOULD LIKE TO SPEAK TO GREGORY</button>
      </div></div>`;
    document.body.append(veil);
    let asked = 0;
    veil.querySelector('.cs-greg').addEventListener('click', () => {
      veil.querySelector('.cs-said').textContent = GREGORY[Math.min(asked++, GREGORY.length - 1)];
    });
    veil.querySelector('.cs-yes').addEventListener('click', () => {
      keep();
      veil.classList.add('cs-out');
      const done = () => { veil.remove(); style.remove(); then && then(); };
      if (matchMedia('(prefers-reduced-motion: reduce)').matches) done();
      else setTimeout(done, 200);
    }, {once: true});
    return true;
  }
  window.Consent = {show};
})();
