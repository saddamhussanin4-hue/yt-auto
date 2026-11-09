import os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

E = os.environ
creds = Credentials(None, refresh_token=E["BLOGGER_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=E["CLIENT_ID"], client_secret=E["CLIENT_SECRET"],
                    scopes=["https://www.googleapis.com/auth/blogger"])
b = build("blogger", "v3", credentials=creds)
BLOG = E["BLOG_ID"]
SITE = "Paisa Smart"
URL = "https://paisasmartpk.blogspot.com"
DATE = "November 2026"

PAGES = {
"About Us": f"""
<h2>Welcome to {SITE}</h2>
<p>{SITE} is a personal finance and career blog written for young people in Pakistan: students, fresh graduates, freelancers and young professionals who want to handle money with more confidence.</p>
<p>Most money advice online is written for readers in other countries, with banks, laws and prices that do not match life here. Our goal is to explain the basics of saving, budgeting, managing debt, building skills and growing your income in plain language, with examples that make sense for a Pakistani reader.</p>
<h2>What you will find here</h2>
<p>Practical guides on budgeting and saving, an introduction to investing concepts, tips for handling loans and credit responsibly, career and job search advice, freelancing and online work, and habits for productivity and personal growth.</p>
<h2>Our approach</h2>
<p>We keep things simple and honest. We do not promise quick riches, and we avoid hype. Articles are educational and general in nature, so please read our <a href="{URL}/p/disclaimer.html">Disclaimer</a> before making financial decisions.</p>
<p>Have a question or a topic you want us to cover? Visit our <a href="{URL}/p/contact-us.html">Contact Us</a> page.</p>
""",
"Contact Us": f"""
<h2>Get in touch</h2>
<p>We would love to hear from you. Whether you have feedback on an article, a topic suggestion, a correction, or a general question, please reach out.</p>
<p>Use the <strong>Contact Form</strong> on this blog (in the sidebar or at the bottom of the page on mobile) to send us a message. Include your name and a valid email address so we can reply.</p>
<p>You can also leave a comment on any post and we will try to respond.</p>
<p>We usually reply within a few working days. Please note that we cannot give personalised financial, legal or tax advice.</p>
""",
"Privacy Policy": f"""
<p><em>Last updated: {DATE}</em></p>
<p>At {SITE} ({URL}), the privacy of our visitors is important to us. This Privacy Policy explains what information is collected when you visit this blog and how it is used.</p>
<h2>Information we collect</h2>
<p>We do not ask you to create an account. If you contact us through the contact form or leave a comment, we receive the name, email address and message you choose to share. We use this only to respond to you and to manage comments.</p>
<h2>Log files and analytics</h2>
<p>Like most websites, this blog is hosted on Google Blogger, which automatically records standard log information such as IP address, browser type, referring pages and time of visit. This information is used to analyse trends and improve the site and is not linked to personally identifiable information.</p>
<h2>Cookies</h2>
<p>This blog and its service providers use cookies to store visitor preferences and to optimise the experience. You can disable cookies in your browser settings, although some features may not work correctly.</p>
<h2>Google AdSense and third party advertising</h2>
<p>This blog may display advertisements served by Google AdSense and other third party vendors. Google uses cookies, including the DoubleClick cookie, to serve ads based on your visits to this and other websites on the internet. You may opt out of personalised advertising by visiting <a href="https://www.google.com/settings/ads" rel="nofollow">Google Ads Settings</a>. You can also learn more at <a href="https://policies.google.com/technologies/ads" rel="nofollow">How Google uses information from sites that use its services</a>.</p>
<p>Third party ad servers or networks may use cookies, JavaScript or web beacons in their advertisements. They automatically receive your IP address when this occurs. {SITE} has no access to or control over these cookies.</p>
<h2>Third party links</h2>
<p>Our articles may link to other websites. We are not responsible for the content or privacy practices of those sites.</p>
<h2>Children's information</h2>
<p>This blog is not directed at children under 13, and we do not knowingly collect personal information from them. If you believe a child has provided information through this site, please contact us and we will remove it.</p>
<h2>Consent and changes</h2>
<p>By using this blog, you agree to this Privacy Policy. We may update it from time to time, and changes will be posted on this page. For questions, please use our <a href="{URL}/p/contact-us.html">Contact Us</a> page.</p>
""",
"Disclaimer": f"""
<p><em>Last updated: {DATE}</em></p>
<p>All content published on {SITE} ({URL}) is for general information and educational purposes only.</p>
<h2>Not financial advice</h2>
<p>We are not licensed financial advisers, tax consultants or lawyers. Nothing on this blog is financial, investment, legal or tax advice. Every person's situation is different, so please do your own research and consult a qualified professional before making financial decisions.</p>
<h2>Accuracy</h2>
<p>We try to keep information accurate and up to date, but we make no guarantees about its completeness or reliability. Rules, rates and products change. Any action you take based on information from this blog is strictly at your own risk.</p>
<h2>Investment risk</h2>
<p>Investing involves risk, including the possible loss of the money you invest. Past performance does not guarantee future results.</p>
<h2>External links</h2>
<p>This blog may contain links to external websites that are not provided or maintained by us. We do not guarantee the accuracy or relevance of information on those sites.</p>
<h2>Advertising</h2>
<p>This blog may display advertisements. Display of an advertisement does not mean we endorse the product or service.</p>
<p>By using this blog, you agree to this disclaimer. Questions can be sent through our <a href="{URL}/p/contact-us.html">Contact Us</a> page.</p>
""",
}

existing = {p["title"] for p in b.pages().list(blogId=BLOG, status=["live", "draft"]).execute().get("items", [])}
for title, html in PAGES.items():
    if title in existing:
        print("Already exists:", title)
        continue
    page = b.pages().insert(blogId=BLOG, body={"title": title, "content": html}, isDraft=False).execute()
    print("Created:", title, page.get("url"))
