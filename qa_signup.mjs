export default async function run(page, ui) {
  const result = {};

  // 1) Is the stylesheet intact? A stray "}" makes these rules vanish.
  result.css = await page.evaluate(() => {
    const panel = document.querySelector('.panel');
    const sel = (s) => { try { return document.querySelector(s) !== null; } catch (e) { return 'error'; } };
    return {
      stylesheetRuleCount: [...document.styleSheets].reduce((n, s) => { try { return n + s.cssRules.length; } catch (e) { return n; } }, 0),
      panelHasBackground: panel ? getComputedStyle(panel).backgroundColor : null,
      roleCardRulePresent: sel('.role-card'),
      authGridRulePresent: sel('.auth-grid'),
      roleOnlyHidden: getComputedStyle(document.querySelector('.role-only.buyer')).display
    };
  });

  // 2) Click "Create a free account" and see what changes.
  result.beforeClick = await page.evaluate(() => ({
    loginPanel: getComputedStyle(document.getElementById('loginPanel')).display,
    rolePanel: getComputedStyle(document.getElementById('roleSelectionPanel')).display,
    signupPanel: getComputedStyle(document.getElementById('signupPanel')).display
  }));

  await page.click('text=Create a free account');
  await page.waitForTimeout(700);

  result.afterClick = await page.evaluate(() => ({
    loginPanel: getComputedStyle(document.getElementById('loginPanel')).display,
    rolePanel: getComputedStyle(document.getElementById('roleSelectionPanel')).display,
    signupPanel: getComputedStyle(document.getElementById('signupPanel')).display,
    roleCardsVisible: [...document.querySelectorAll('.role-card')].map(c => {
      const r = c.getBoundingClientRect();
      return { title: c.querySelector('h4')?.textContent, w: Math.round(r.width), h: Math.round(r.height) };
    }),
    roleCardBackground: getComputedStyle(document.querySelector('.role-card')).backgroundImage.slice(0, 40)
  }));

  // 3) Pick "Buyer" — should reveal the signup form with buyer fields.
  await page.click('.role-card >> text=Buyer');
  await page.waitForTimeout(700);

  result.afterRole = await page.evaluate(() => ({
    rolePanel: getComputedStyle(document.getElementById('roleSelectionPanel')).display,
    signupPanel: getComputedStyle(document.getElementById('signupPanel')).display,
    signupRoleValue: document.getElementById('signupRole').value,
    signupTitle: document.getElementById('signupTitle').textContent,
    buyerFieldsDisplay: getComputedStyle(document.getElementById('buyerFields')).display,
    signupPanelVisibleInViewport: (() => {
      const r = document.querySelector('#signupPanel').getBoundingClientRect();
      return { w: Math.round(r.width), h: Math.round(r.height), top: Math.round(r.top) };
    })()
  }));

  return result;
}
