"""Offline invoice fixtures for template verification.

Kept out of generate_invoice.py so test data does not ship inside the renderer.
Reachable from the CLI via --test --variant <name>.
"""

import sys

TEST_INVOICES = {
    "uk": {
        "invoice": {
            "invoiceId": "0000000380",
            "invoiceDate": "10.02.2026",
            "originDate": "10.02.2026",
            "exTaxTotal": "4753.11",
            "taxTotal": "0",
            "inTaxTotal": "4753.11",
            "partnerTaxNbr": "382837127",
            "addressStr": "Longmoor Road",
            "note": "",
            "paymentMode": {"name": "По сметка / By Bank Transfer EFT"},
            "paymentCondition": {"name": "При получаване"},
        },
        "partner": {
            "fullName": "Old Thorns Golf Hotel & Country Estate Ltd",
            "taxNbr": "382837127",
            "registrationCode": "REG EN&WE #1781016",
            "_address": {"fullName": "Longmoor Road", "city": "Liphook GU30 7PE, UK"},
        },
        "contact": {"fullName": "Cathal Lynch"},
        "company": {
            "name": "BEEHIVE HOSPITALITY LTD",
            "_partner": {
                "fullName": "Vladimir Martinov",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Direct Guest Consulting Services (Jan'26)Res", "qty": 433, "price": "7.00", "exTaxTotal": "3031.00", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 2, "productName": "Direct Guest Consulting Services (Jan'26) Tel", "qty": 1019, "price": "1.69", "exTaxTotal": "1722.11", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EXPORT", "rate": "0", "base": "4753.11", "tax_amount": "0", "total": "4753.11"}],
    },
    "eu": {
        "invoice": {
            "invoiceId": "0000000385",
            "invoiceDate": "02.03.2026",
            "originDate": "02.03.2026",
            "exTaxTotal": "17721",
            "taxTotal": "0",
            "inTaxTotal": "17721",
            "partnerTaxNbr": "BE0894232508",
            "addressStr": "Rue Capouillet 50, Boite 28",
            "note": "",
            "paymentMode": {"name": "По сметка"},
            "paymentCondition": {"name": "При получаване / Due upon receipt"},
        },
        "partner": {
            "fullName": "Everland SPRL",
            "taxNbr": "BE0894232508",
            "registrationCode": "",
            "_address": {"fullName": "Rue Capouillet 50, Boite 28", "city": "Brussels - Belgium"},
        },
        "contact": {"fullName": "Avi Haim"},
        "company": {
            "name": "BEEHIVE HOSPITALITY LTD",
            "_partner": {
                "fullName": "Julieta Brandao",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Jivopisna Str", "city": "Sofia - Bulgaria"},
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Consulting services \u2013 Mar 2026", "qty": 1, "price": "15141", "exTaxTotal": "15141", "_taxCodes": ["BG_SALES_EU"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 2, "productName": "Fleur de Ville Package \u2013 Feb 2026", "qty": 1, "price": "2400", "exTaxTotal": "2400", "_taxCodes": ["BG_SALES_EU"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 3, "productName": "Additional coverage \u2013 Feb 2026", "qty": 1, "price": "180", "exTaxTotal": "180", "_taxCodes": ["BG_SALES_EU"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EU", "rate": "0", "base": "17721", "tax_amount": "0", "total": "17721"}],
    },
    "gb": {
        "invoice": {
            "invoiceId": "0000000384",
            "invoiceDate": "02.03.2026",
            "originDate": "02.03.2026",
            "exTaxTotal": "4196.27",
            "taxTotal": "0",
            "inTaxTotal": "4196.27",
            "partnerTaxNbr": "GB168460290",
            "addressStr": "7th Floor, 2 Portman Street,",
            "note": "",
            "paymentMode": {"name": "По сметка / By Bank Transfer EFT"},
            "paymentCondition": {"name": "При получаване"},
        },
        "partner": {
            "fullName": "Sea Containers Hotel Limited",
            "taxNbr": "GB168460290",
            "registrationCode": "REG EN&WE # 07753407",
            "_address": {"fullName": "7th Floor, 2 Portman Street,", "city": "London W1H 6DU"},
        },
        "contact": {"fullName": "PJ Kenny"},
        "company": {
            "name": "BEEHIVE HOSPITALITY LTD",
            "_partner": {
                "fullName": "Vladimir Martinov",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Direct Guest Services SCL (Feb'26) Res", "description": "SCL - February 2026", "qty": 89, "price": "7.90", "exTaxTotal": "703.10", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 2, "productName": "Direct Guest Services SCL (Feb'26) Tel", "description": "SCL - February 2026", "qty": 1172, "price": "1.69", "exTaxTotal": "1980.68", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 3, "productName": "Direct Guest Services OHS (Feb'26) Res", "description": "OHS - February 2026", "qty": 80, "price": "7.90", "exTaxTotal": "632.00", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
            {"sequence": 4, "productName": "Direct Guest Services OHS (Feb'26) Tel", "description": "OHS - February 2026", "qty": 521, "price": "1.69", "exTaxTotal": "880.49", "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EXPORT", "rate": "0", "base": "4196.27", "tax_amount": "0", "total": "4196.27"}],
    },
    "gbp": {
        "invoice": {
            "invoiceId": "0000000406",
            "invoiceDate": "05.08.2026",
            "originDate": "05.08.2026",
            "currency": {"code": "GBP", "name": "Pound Sterling"},
            "exTaxTotal": "40833.33",
            "taxTotal": "0",
            "inTaxTotal": "40833.33",
            "companyExTaxTotal": "47636.16",
            "companyTaxTotal": "0",
            "companyInTaxTotal": "47636.16",
            "partnerTaxNbr": "GB446123021",
            "addressStr": "C/O Brennan Herriott & Co, 1 Blatchington Road",
            "note": "",
            "paymentMode": {"name": "По банков път // Bank Transfer"},
            "paymentCondition": {"name": "Незабавно плащане // Payment Upon Receipt"},
        },
        "partner": {
            "fullName": "DAVIS ANISTON STALLARD LTD",
            "name": "DAVIS ANISTON STALLARD LTD",
            "taxNbr": "GB446123021",
            "registrationCode": "",
            "_address": {"fullName": "1 Blatchington Road", "city": "Hove BN3 3YP"},
        },
        "contact": {},
        "company": {
            "name": "Бихайв Хоспиталити ООД // Beehive Hospitality LTD",
            "_partner": {
                "fullName": "Beehive Hospitality LTD",
                "name": "Beehive Hospitality LTD",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
            "_key_contact": "Vladimir Martinov",
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Consulting Operational Service", "qty": 1,
             "price": "40833.33", "exTaxTotal": "40833.33",
             "_taxCodes": ["BG_SALES_EXPORT"], "_taxRates": [0], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_EXPORT", "rate": "0",
                           "base": "40833.33", "tax_amount": "0", "total": "40833.33"}],
    },
    "bg": {
        "invoice": {
            "invoiceId": "0000000390",
            "invoiceDate": "15.03.2026",
            "originDate": "15.03.2026",
            "exTaxTotal": "5000.00",
            "taxTotal": "1000.00",
            "inTaxTotal": "6000.00",
            "partnerTaxNbr": "BG123456789",
            "addressStr": "бул. Витоша 100",
            "note": "Консултатска дейност",
            "paymentMode": {"name": "По сметка"},
            "paymentCondition": {"name": "30 дни"},
        },
        "partner": {
            "fullName": "Тест Клиент ЕООД",
            "name": "Тест Клиент ЕООД",
            "taxNbr": "BG123456789",
            "registrationCode": "123456789",
            "_address": {"fullName": "бул. Витоша 100", "city": "София"},
        },
        "contact": {"fullName": "Иван Иванов", "name": "Иванов", "firstName": "Иван"},
        "company": {
            "name": "Бихайв Хоспиталити ООД // Beehive Hospitality LTD",
            "_partner": {
                "fullName": "Beehive Hospitality LTD",
                "name": "Beehive Hospitality LTD",
                "taxNbr": "BG202984336",
                "registrationCode": "202984336",
                "fixedPhone": "+359 2 439 1563",
            },
            "_address": {"fullName": "3A Zhivopisna Str", "city": "Sofia - Bulgaria"},
            "_key_contact": "Vladimir Martinov",
        },
        "bank": {
            "iban": "BG91PRCB92301447324310",
            "_bank": {"fullName": "Pro-credit Bank Bulgaria", "code": "PRCBBGSF"},
        },
        "lines": [
            {"sequence": 1, "productName": "Consulting services \u2013 Mar 2026", "qty": 1, "price": "3000.00", "exTaxTotal": "3000.00", "_taxCodes": ["BG_SALES_20P"], "_taxRates": [20], "_productType": "service"},
            {"sequence": 2, "productName": "Software development \u2013 Mar 2026", "qty": 1, "price": "2000.00", "exTaxTotal": "2000.00", "_taxCodes": ["BG_SALES_20P"], "_taxRates": [20], "_productType": "service"},
        ],
        "tax_breakdown": [{"tax_code": "BG_SALES_20P", "rate": "20", "base": "5000.00", "tax_amount": "1000.00", "total": "6000.00"}],
    },
}


def generate_test_invoice(variant="uk"):
    """Generate a test invoice without Axelor for template verification."""
    if variant not in TEST_INVOICES:
        print(f"Unknown variant '{variant}'. Available: {', '.join(TEST_INVOICES.keys())}")
        sys.exit(1)
    return TEST_INVOICES[variant]
