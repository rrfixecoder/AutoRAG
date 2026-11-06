using Microsoft.AspNetCore.Mvc;

namespace AutoRAG.Web.Controllers
{
    public class LoggedInController : Controller
    {
        public IActionResult Index()
        {
            return View();
        }
    }
}
