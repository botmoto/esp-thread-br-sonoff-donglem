// SPDX-License-Identifier: Apache-2.0
// Set CHROME_PATH and install playwright-core. All requests use fixtures.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
const {chromium} = createRequire(import.meta.url)('playwright-core');
const file = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const assets = {
    '/settings.html': file('../web/settings.html'),
    '/static/api.js': file('../../esp_ot_br_server/frontend/static/api.js'),
    '/static/style.css': file('../../esp_ot_br_server/frontend/static/style.css'),
    '/br/web-extension.js': file('../web/extension.js'),
    '/br/backup-crypto.js': ''
};
const settings = [
    {group:'Link', key:'link.max_frame_retries_direct', label:'Retries', description:'MAC retransmissions',
        type:'int', min:0, max:15, configured:3, default:1},
    {group:'Thread', key:'thread.router_eligible', label:'Router eligible', description:'Can become leader',
        type:'bool', configured:null, default:true},
    {group:'Device', key:'device.hostname', label:'Hostname', description:'Single-label mDNS name',
        type:'string', configured:'mesh-a', default:'esp-ot-br', requires_restart:true},
    {group:'Device', key:'device.wifi_power', label:'Wi-Fi power', description:'Latency or balanced',
        type:'enum', options:['latency','balanced'], configured:null, default:'latency', requires_restart:true}
];
const browser = await chromium.launch({executablePath:process.env.CHROME_PATH, headless:true});
try {
    const page = await browser.newPage({viewport:{width:1080,height:800}});
    page.setDefaultTimeout(4000);
    const errors = [], calls = [], posts = [];
    let fail = false;
    page.on('pageerror', error => errors.push(String(error)));
    await page.route('**/*', route => {
        const req = route.request(), path = new URL(req.url()).pathname + new URL(req.url()).search;
        if (Object.hasOwn(assets, path)) return route.fulfill({body:assets[path], contentType:
            path.endsWith('js') ? 'application/javascript' : path.endsWith('css') ? 'text/css' : 'text/html'});
        if (path === '/favicon.ico') return route.fulfill({status:204});
        if (req.method() === 'GET') {
            calls.push(path);
            return route.fulfill({json:{error:0,result:path === '/br/settings' ? {settings} : {}}});
        }
        const body = req.postDataJSON();
        posts.push([path, body]);
        if (fail) return route.fulfill({json:{error:1,message:'Rejected'}});
        const changes = {};
        for (const s of settings) {
            if (path.endsWith('/reset') && (!body.keys || body.keys.includes(s.key))) s.configured = null;
            if (Object.hasOwn(body, s.key)) {
                s.configured = body[s.key];
                changes[s.key] = s.requires_restart ? 'restart_required' : 'applied';
            }
        }
        return route.fulfill({json:{error:0,result:{settings, changes}}});
    });
    await page.goto('http://settings.test/settings.html');
    await page.waitForSelector('#set-0');
    const pending = () => page.textContent('#pendingCount');
    const shown = () => page.locator('.setting-row:visible').count();
    const guarded = () => page.evaluate(() => !window.dispatchEvent(new Event('beforeunload', {cancelable:true})));
    assert.equal(await guarded(),false);
    for (const [term, count] of [['DEVICE',2],['retransmissions',1],['max_frame',1],['Router leader',1],['<img>',0]]) {
        await page.fill('#settingsFilter',term);
        assert.equal(await shown(),count);
    }
    await page.getByRole('button', {name:'Clear filters'}).click();
    await page.click('#groupLinks a[href="#group-2"]');
    assert(page.url().endsWith('#group-2'));
    await page.fill('#set-0','4.5');
    await page.selectOption('#set-1','false');
    assert.equal(await guarded(),true);
    await page.check('#pendingOnly');
    assert.equal(await shown(),2);
    await page.fill('#set-0','3');
    await page.keyboard.type('5');
    assert.equal(await page.inputValue('#set-0'),'35');
    await page.fill('#set-0','4.5');
    await page.fill('#settingsFilter','thread');
    assert.match(await pending(), /2 pending.*1 hidden.*1 invalid/);
    await page.click('#saveBtn');
    assert(await page.locator('#set-0:focus').count());
    assert.match(await page.textContent('#error-0'),/whole number/);
    await page.fill('#set-0','16');
    await page.click('#saveBtn');
    await page.fill('#set-0','3');
    assert.equal(await pending(),'1 pending');
    await page.fill('#set-2','Invalid-host');
    await page.click('#saveBtn');
    assert(await page.locator('#set-2:focus').count());
    assert.deepEqual(posts,[]);
    await page.fill('#set-2','mesh-b');
    await page.selectOption('#set-3','balanced');
    await page.fill('#settingsFilter','power');
    fail = true;
    await page.click('#saveBtn');
    await page.waitForSelector('#_toast:text("Rejected")');
    assert.match(await pending(),/3 pending.*2 hidden/);
    fail = false;
    await page.click('#saveBtn');
    await page.waitForSelector('#saveBtn:disabled');
    assert.match(await page.textContent('#_toast'),/restart/);
    assert.deepEqual(posts[1],['/br/settings',{'thread.router_eligible':false,'device.hostname':'mesh-b','device.wifi_power':'balanced'}]);
    assert.equal(await guarded(),false);
    await page.getByRole('button', {name:'Clear filters'}).click();
    await page.fill('#set-0','7');
    await page.click('#row-2 button');
    await page.waitForSelector('#row-2 button:disabled');
    assert.deepEqual(posts[2],['/br/settings/reset',{keys:['device.hostname']}]);
    assert.equal(await page.inputValue('#set-0'),'7');
    await page.setViewportSize({width:375,height:740});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.click('#discardBtn');
    await page.click('#modalCancel');
    assert.equal(await pending(),'1 pending');
    await page.click('#discardBtn');
    await page.click('#modalConfirm');
    assert.equal(await page.inputValue('#set-0'),'3');
    assert.equal(await guarded(),false);
    await page.fill('#set-0','');
    await page.click('#saveBtn');
    await page.waitForSelector('#saveBtn:disabled');
    assert.deepEqual(posts[3],['/br/settings',{'link.max_frame_retries_direct':null}]);
    await page.getByText('Reset all to defaults').click();
    assert.match(await page.textContent('#modalBody'), /Wi-Fi power mode.*Wi-Fi credentials/);
    await page.click('#modalCancel');
    assert.equal(posts.length,4);
    assert.deepEqual(calls.sort(),['/br/dataset','/br/settings','/br/wifi']);
    assert.deepEqual(errors,[]);
    console.log('PASS local search, pending and hidden edits, validation, save/reset payloads, unload guard, mobile');
} finally { await browser.close(); }
