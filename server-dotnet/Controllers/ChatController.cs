using Microsoft.AspNetCore.Mvc;
using System.Net.Http.Headers;

[ApiController]
[Route("api")]
public class ChatController : ControllerBase
{
    private readonly HttpClient _httpClient;
    private readonly string sharedDataPath = Path.Combine(Directory.GetCurrentDirectory(), "..", "shared-data");

    public ChatController(HttpClient httpClient)
    {
        _httpClient = httpClient;
        httpClient.Timeout = TimeSpan.FromSeconds(300); // 5 minutes

    }

    [HttpPost("upload")]
    public async Task<IActionResult> UploadPDF([FromForm] IFormFile file)
    {
        var ext = Path.GetExtension(file.FileName).ToLower();
        if (ext != ".pdf")
            return BadRequest("Only PDF files are supported.");

        // Ensure the shared-data directory exists
        Directory.CreateDirectory(sharedDataPath);

        // Save file into shared-data
        var filePath = Path.Combine(sharedDataPath, file.FileName);

        using (var stream = System.IO.File.Create(filePath))
            await file.CopyToAsync(stream);

        // Normalize path for Python (use forward slashes)
        var normalizedPath = filePath.Replace("\\", "/");

        // Send path to Python API
        var response = await _httpClient.PostAsJsonAsync("http://localhost:8000/load-doc", new { path = normalizedPath });
        var result = await response.Content.ReadAsStringAsync();

        if (!response.IsSuccessStatusCode)
        {
            Console.WriteLine($"[ERROR] Upload failed: {result}");
            return StatusCode((int)response.StatusCode, result);
        }

        return Ok(new { message = result });
    }

    [HttpPost("ask")]
    public async Task<IActionResult> AskQuestion([FromBody] QuestionRequest request)
    {
        if (string.IsNullOrWhiteSpace(request?.Question))
        {
            Console.WriteLine("[ERROR] 'question' field is missing.");
            return BadRequest(new { error = "The 'question' field is required." });
        }

        try
        {
            Console.WriteLine($"[DEBUG] Sending question to Python backend: {request.Question}");

            var response = await _httpClient.PostAsJsonAsync("http://localhost:8000/ask", request);
            var content = await response.Content.ReadAsStringAsync();

            if (!response.IsSuccessStatusCode)
            {
                Console.WriteLine($"[ERROR] Python backend responded with {response.StatusCode}: {content}");
                return StatusCode((int)response.StatusCode, new { error = content });
            }

            Console.WriteLine($"[DEBUG] Received answer: {content}");
            return Ok(new { answer = content });
        }
        catch (HttpRequestException httpEx)
        {
            Console.WriteLine($"[ERROR] HTTP request failed: {httpEx.Message}");
            return StatusCode(503, new { error = "Backend service unavailable." });
        }
        catch (Exception ex)
        {
            Console.WriteLine($"[ERROR] Unexpected error: {ex.Message}");
            return StatusCode(500, new { error = ex.Message });
        }
    }

}

public class QuestionRequest
{
    public string Question { get; set; }
}
