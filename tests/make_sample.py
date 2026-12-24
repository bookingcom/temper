"""Make a small sample project for a test run of Temper.

    python3 tests/make_sample.py <folder>                  Python, unittest, make test
    python3 tests/make_sample.py <folder> --java maven     Java 11, JUnit 5, mvn -q test
    python3 tests/make_sample.py <folder> --java gradle    Java 11, JUnit 5, gradle test
    python3 tests/make_sample.py <folder> --ts             TypeScript, node --test (Node 22.18 or later), npm test

The project is a shopping cart with a test suite of seconds, one commit, and REQUESTS.md with three requests:
one bug, one clear feature and one vague feature.
"""
import os
import subprocess
import sys

REQUESTS = """# Three requests for a Temper run

Type one of them after `/temper:temper` (the bug after `/temper:fix`).

## 1. A bug

/temper:fix "The code SAVE10 can be applied two times to one cart, and then the total is 20% lower. A code
must count only one time."

## 2. A clear feature

/temper:temper "Limit the quantity of one item in a cart to 10. To add more than 10 of one item must fail with
a clear error, and the cart must stay as it was."

## 3. A vague feature

/temper:temper "Make the cart better for customers who come back often."
"""

README = """# Cart

A small shopping cart: add and remove items, apply discount codes, compute the total in cents.

Run the tests: `%s`
"""

PY_CART = '''"""A shopping cart. Prices are in cents."""

CODES = {"SAVE10": 10, "SAVE25": 25}


class Cart:
    def __init__(self):
        self.items = {}
        self.codes = []

    def add(self, name, price, quantity=1):
        if quantity < 1:
            raise ValueError("the quantity must be 1 or more")
        if price < 0:
            raise ValueError("the price must not be below 0")
        old_price, old_quantity = self.items.get(name, (price, 0))
        self.items[name] = (price, old_quantity + quantity)

    def remove(self, name):
        if name not in self.items:
            raise KeyError(name)
        del self.items[name]

    def apply_code(self, code):
        if code not in CODES:
            raise ValueError("unknown code: %s" % code)
        self.codes.append(code)

    def subtotal(self):
        return sum(price * quantity for price, quantity in self.items.values())

    def total(self):
        total = self.subtotal()
        for code in self.codes:
            total -= self.subtotal() * CODES[code] // 100
        return max(total, 0)
'''

PY_TEST = '''import unittest

from cart.cart import Cart


class CartTest(unittest.TestCase):
    def test_an_empty_cart_costs_nothing(self):
        self.assertEqual(Cart().total(), 0)

    def test_the_total_adds_each_item(self):
        cart = Cart()
        cart.add("pen", 150, 2)
        cart.add("book", 1200)
        self.assertEqual(cart.total(), 1500)

    def test_the_same_item_two_times_adds_the_quantity(self):
        cart = Cart()
        cart.add("pen", 150)
        cart.add("pen", 150, 3)
        self.assertEqual(cart.items["pen"], (150, 4))

    def test_remove_an_item(self):
        cart = Cart()
        cart.add("pen", 150)
        cart.remove("pen")
        self.assertEqual(cart.total(), 0)

    def test_a_code_lowers_the_total(self):
        cart = Cart()
        cart.add("book", 1000)
        cart.apply_code("SAVE10")
        self.assertEqual(cart.total(), 900)

    def test_an_unknown_code_is_refused(self):
        with self.assertRaises(ValueError):
            Cart().apply_code("FREE")

    def test_a_quantity_below_one_is_refused(self):
        with self.assertRaises(ValueError):
            Cart().add("pen", 150, 0)


if __name__ == "__main__":
    unittest.main()
'''

JAVA_CART = '''package sample;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** A shopping cart. Prices are in cents. */
public class Cart {
    static final Map<String, Integer> CODES = Map.of("SAVE10", 10, "SAVE25", 25);

    private final Map<String, long[]> items = new LinkedHashMap<>();
    private final List<String> codes = new ArrayList<>();

    public void add(String name, long price, int quantity) {
        if (quantity < 1) {
            throw new IllegalArgumentException("the quantity must be 1 or more");
        }
        if (price < 0) {
            throw new IllegalArgumentException("the price must not be below 0");
        }
        long[] old = items.getOrDefault(name, new long[] {price, 0});
        items.put(name, new long[] {price, old[1] + quantity});
    }

    public void add(String name, long price) {
        add(name, price, 1);
    }

    public int quantity(String name) {
        long[] item = items.get(name);
        return item == null ? 0 : (int) item[1];
    }

    public void remove(String name) {
        if (items.remove(name) == null) {
            throw new IllegalArgumentException("not in the cart: " + name);
        }
    }

    public void applyCode(String code) {
        if (!CODES.containsKey(code)) {
            throw new IllegalArgumentException("unknown code: " + code);
        }
        codes.add(code);
    }

    public long subtotal() {
        long sum = 0;
        for (long[] item : items.values()) {
            sum += item[0] * item[1];
        }
        return sum;
    }

    public long total() {
        long total = subtotal();
        for (String code : codes) {
            total -= subtotal() * CODES.get(code) / 100;
        }
        return Math.max(total, 0);
    }
}
'''

JAVA_TEST = '''package sample;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

import org.junit.jupiter.api.Test;

class CartTest {
    @Test
    void anEmptyCartCostsNothing() {
        assertEquals(0, new Cart().total());
    }

    @Test
    void theTotalAddsEachItem() {
        Cart cart = new Cart();
        cart.add("pen", 150, 2);
        cart.add("book", 1200);
        assertEquals(1500, cart.total());
    }

    @Test
    void theSameItemTwoTimesAddsTheQuantity() {
        Cart cart = new Cart();
        cart.add("pen", 150);
        cart.add("pen", 150, 3);
        assertEquals(4, cart.quantity("pen"));
    }

    @Test
    void removeAnItem() {
        Cart cart = new Cart();
        cart.add("pen", 150);
        cart.remove("pen");
        assertEquals(0, cart.total());
    }

    @Test
    void aCodeLowersTheTotal() {
        Cart cart = new Cart();
        cart.add("book", 1000);
        cart.applyCode("SAVE10");
        assertEquals(900, cart.total());
    }

    @Test
    void anUnknownCodeIsRefused() {
        assertThrows(IllegalArgumentException.class, () -> new Cart().applyCode("FREE"));
    }

    @Test
    void aQuantityBelowOneIsRefused() {
        assertThrows(IllegalArgumentException.class, () -> new Cart().add("pen", 150, 0));
    }
}
'''

POM = '''<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
  <modelVersion>4.0.0</modelVersion>
  <groupId>sample</groupId>
  <artifactId>cart</artifactId>
  <version>1.0.0</version>
  <properties>
    <maven.compiler.release>11</maven.compiler.release>
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
  </properties>
  <dependencies>
    <dependency>
      <groupId>org.junit.jupiter</groupId>
      <artifactId>junit-jupiter</artifactId>
      <version>5.10.2</version>
      <scope>test</scope>
    </dependency>
  </dependencies>
  <build>
    <plugins>
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-compiler-plugin</artifactId>
        <version>3.13.0</version>
      </plugin>
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-surefire-plugin</artifactId>
        <version>3.2.5</version>
      </plugin>
    </plugins>
  </build>
</project>
'''

GRADLE = '''plugins {
    id 'java'
}

repositories {
    mavenCentral()
}

dependencies {
    testImplementation 'org.junit.jupiter:junit-jupiter:5.10.2'
    testRuntimeOnly 'org.junit.platform:junit-platform-launcher'
}

tasks.withType(JavaCompile).configureEach {
    options.release = 11
}

test {
    useJUnitPlatform()
}
'''


TS_CART = """// A shopping cart. Prices are in cents. Node runs this file as it is: types only, no build step.
export const CODES: Record<string, number> = { SAVE10: 10, SAVE25: 25 };

export class Cart {
  items: Map<string, [number, number]> = new Map();
  codes: string[] = [];

  add(name: string, price: number, quantity: number = 1): void {
    if (quantity < 1) throw new Error("the quantity must be 1 or more");
    if (price < 0) throw new Error("the price must not be below 0");
    const old = this.items.get(name);
    this.items.set(name, [price, (old ? old[1] : 0) + quantity]);
  }

  remove(name: string): void {
    if (!this.items.delete(name)) throw new Error("no item " + name);
  }

  applyCode(code: string): void {
    if (!(code in CODES)) throw new Error("unknown code: " + code);
    this.codes.push(code);
  }

  subtotal(): number {
    let sum = 0;
    for (const [price, quantity] of this.items.values()) sum += price * quantity;
    return sum;
  }

  total(): number {
    let total = this.subtotal();
    for (const code of this.codes) total -= Math.floor((this.subtotal() * CODES[code]) / 100);
    return Math.max(total, 0);
  }
}
"""

TS_TEST = """import { test } from "node:test";
import assert from "node:assert/strict";
import { Cart } from "../src/cart.ts";

test("an empty cart costs nothing", () => {
  assert.equal(new Cart().total(), 0);
});

test("the total adds each item", () => {
  const cart = new Cart();
  cart.add("pen", 150, 2);
  cart.add("book", 1200);
  assert.equal(cart.total(), 1500);
});

test("the same item two times adds the quantity", () => {
  const cart = new Cart();
  cart.add("pen", 150);
  cart.add("pen", 150, 3);
  assert.deepEqual(cart.items.get("pen"), [150, 4]);
});

test("remove an item", () => {
  const cart = new Cart();
  cart.add("pen", 150);
  cart.remove("pen");
  assert.equal(cart.total(), 0);
});

test("a code lowers the total", () => {
  const cart = new Cart();
  cart.add("book", 1000);
  cart.applyCode("SAVE10");
  assert.equal(cart.total(), 900);
});

test("an unknown code is refused", () => {
  assert.throws(() => new Cart().applyCode("FREE"));
});

test("a quantity below one is refused", () => {
  assert.throws(() => new Cart().add("pen", 150, 0));
});
"""

PACKAGE = """{
  "name": "cart",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test"
  }
}
"""


def files_for(kind):
    if kind == "python":
        return {"cart/__init__.py": "", "cart/cart.py": PY_CART, "tests/__init__.py": "",
                "tests/test_cart.py": PY_TEST, "Makefile": "test:\n\tpython3 -m unittest discover -s tests -q\n",
                ".gitignore": "__pycache__/\n", "README.md": README % "make test"}
    if kind == "typescript":
        return {"package.json": PACKAGE, "src/cart.ts": TS_CART, "test/cart.test.ts": TS_TEST,
                ".gitignore": "node_modules/\n", "README.md": README % "npm test"}
    java = {"src/main/java/sample/Cart.java": JAVA_CART, "src/test/java/sample/CartTest.java": JAVA_TEST}
    if kind == "maven":
        java.update({"pom.xml": POM, ".gitignore": "target/\n", "README.md": README % "mvn -q test"})
    else:
        java.update({"build.gradle": GRADLE, "settings.gradle": "rootProject.name = 'cart'\n",
                     ".gitignore": ".gradle/\nbuild/\n", "README.md": README % "gradle test"})
    return java


def git(folder, *args):
    subprocess.run(["git", "-C", folder] + list(args), check=True, capture_output=True)


def main(argv):
    if len(argv) == 1:
        folder, kind = argv[0], "python"
    elif len(argv) == 3 and argv[1] == "--java" and argv[2] in ("maven", "gradle"):
        folder, kind = argv[0], argv[2]
    elif len(argv) == 2 and argv[1] == "--ts":
        folder, kind = argv[0], "typescript"
    else:
        print("Usage: make_sample.py <folder> [--java maven | --java gradle | --ts]")
        return 2
    folder = os.path.abspath(folder)
    if os.path.exists(folder) and os.listdir(folder):
        print("The folder %s is not empty. Give a new folder." % folder)
        return 2
    files = files_for(kind)
    files["REQUESTS.md"] = REQUESTS
    for rel, text in files.items():
        path = os.path.join(folder, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    subprocess.run(["git", "init", "-q", "-b", "main", folder], check=True)
    named = subprocess.run(["git", "-C", folder, "config", "user.email"], capture_output=True, text=True).stdout
    if not named.strip():
        git(folder, "config", "user.name", "Temper sample")
        git(folder, "config", "user.email", "sample@example.invalid")
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "-m", "The sample project")
    print("The %s sample is in %s. The requests are in REQUESTS.md." % (kind, folder))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
