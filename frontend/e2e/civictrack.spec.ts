import { expect, test } from '@playwright/test'

// Needs the demo data: python -m app.cli seed
const password = process.env.DEMO_PASSWORD ?? ''

async function signIn(page: import('@playwright/test').Page, email: string) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByRole('heading', { name: /Hello/ })).toBeVisible()
}

test('citizen reports, officer fixes, citizen closes', async ({ browser }) => {
  const title = `Pothole near the school ${Date.now()}`
  const citizen = await (await browser.newContext()).newPage()
  await signIn(citizen, 'citizen@civictrack.dev')
  await citizen.getByRole('link', { name: 'Report a problem' }).first().click()
  await citizen.getByLabel('Title').fill(title)
  await citizen.getByLabel('Description').fill('The road has a deep hole and bikes fall into it.')
  await expect(citizen.getByRole('button', { name: /Roads and sidewalks \d+%/ })).toBeVisible()
  await citizen.getByLabel('Address or landmark').fill('Main Street 5')
  await citizen.locator('.leaflet-container').click()
  await citizen.getByLabel('Category').selectOption({ label: 'Roads and sidewalks' })
  await citizen.getByRole('button', { name: 'Send report' }).click()
  await expect(citizen.getByRole('heading', { name: title })).toBeVisible()

  const officer = await (await browser.newContext()).newPage()
  await signIn(officer, 'officer@civictrack.dev')
  await officer.getByRole('link', { name: 'Complaints' }).click()
  await officer.getByPlaceholder(/Search title/).fill(title)
  await officer.getByRole('link', { name: title }).click()
  await officer.getByLabel('Message to the reporter').fill('A team is on the way.')
  await officer.getByRole('button', { name: 'Start work' }).click()
  await officer.getByRole('button', { name: 'Mark as resolved' }).click()

  await citizen.reload()
  await expect(citizen.getByText('A team is on the way.')).toBeVisible()
  await citizen.getByRole('radio', { name: '5 of 5' }).click()
  await citizen.getByRole('button', { name: 'Yes, close it' }).click()
  await expect(citizen.getByText('5 of 5')).toBeVisible()
})

test('citizen cannot open admin pages', async ({ page }) => {
  await signIn(page, 'citizen@civictrack.dev')
  await page.goto('/app/users')
  await expect(page).toHaveURL(/\/app$/)
})

test('admin adds a sensor and gets the settings for the device', async ({ page }) => {
  const name = `Bin ${Date.now()}`
  await signIn(page, 'admin@civictrack.dev')
  await page.goto('/app/sensors')
  await page.getByRole('button', { name: 'Add a sensor' }).click()
  await page.getByLabel('Name').fill(name)
  await page.getByLabel('Address').fill('Main Street 5')
  await page.getByRole('dialog').locator('.leaflet-container').click()
  await page.getByRole('button', { name: 'Add sensor' }).click()
  await expect(page.getByText('SENSOR_KEY = "')).toBeVisible()
  await page.getByRole('button', { name: 'Done' }).click()
  await page.getByRole('link', { name }).click()
  await expect(page.getByText('No message yet').first()).toBeVisible()
  page.on('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Remove' }).click()
  await expect(page.getByRole('heading', { name: 'City sensors' })).toBeVisible()
  await expect(page.getByRole('link', { name })).toHaveCount(0)
})
