package dev.lasernotes;

import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

public class StoreTest {
  @Test public void preservesUneditedFieldsAcrossRetries() throws Exception {
    JSONObject original = Store.fresh(true).put("rev", "1");
    JSONObject local = Store.parse(original.toString()).put("body", "- [x] Bread").put("base", original);
    JSONObject remote = Store.parse(original.toString()).put("rev", "2").put("state", "trash")
        .put("title", "Groceries").put("body", "Other text");
    Store.rebase(local, remote);
    assertEquals(original.getString("id"), local.getString("id"));
    assertEquals("Groceries", local.getString("title"));
    assertEquals("trash", local.getString("state"));
    assertEquals("- [x] Bread", local.getString("body"));
    JSONObject latest = Store.parse(remote.toString()).put("rev", "3").put("title", "Shopping");
    Store.rebase(local, latest);
    assertEquals("Shopping", local.getString("title"));
    assertEquals("3", local.getString("rev"));
    assertEquals("- [x] Bread", local.getString("body"));
  }

  @Test public void pendingLegacyEditKeepsItsIdAndContent() throws Exception {
    JSONObject local = Store.fresh(false).put("title", "Offline");
    JSONObject remote = Store.parse(local.toString()).put("rev", "2").put("title", "Online");
    Store.rebase(local, remote);
    assertEquals(remote.getString("id"), local.getString("id"));
    assertEquals("Offline", local.getString("title"));
    assertEquals("2", local.getString("rev"));
  }
}
